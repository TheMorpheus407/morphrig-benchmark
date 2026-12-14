#!/usr/bin/env python3
"""Author the MORPHRIG cyberpunk Operative character: skeleton + meshes (LOD0/1/2).

Ground origin, Z-up. Character forward = -Y, right = +X. Standing height 1.80 m.

Usage:
  blender -b --factory-startup -P build_character.py -- <output_blend>
"""
import bpy
import math
import sys
import numpy as np
from mathutils import Vector, Matrix, Euler
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geom_utils

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUTPUT = argv[0] if argv else "/tmp/Operative.blend"
LOD = int(argv[1]) if len(argv) > 1 else 0

# ---------------------------------------------------------------- skeleton
# (mirrors build_skeleton.py; defined here to keep one invocation)
def build_skeleton(scene):
    arm = bpy.data.armatures.new("OperativeSkeleton")
    arm_obj = bpy.data.objects.new("OperativeSkeleton", arm)
    scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.show_in_front = True

    with bpy.context.temp_override(object=arm_obj, active_object=arm_obj, scene=scene):
        bpy.ops.object.mode_set(mode="EDIT")
        eb = arm.edit_bones

        def B(name, head, tail, parent=None, use_inherit=False):
            b = eb.new(name)
            b.head = Vector(head)
            b.tail = Vector(tail)
            b.use_inherit_rotation = use_inherit
            b.use_connect = False
            if parent:
                pb = eb.get(parent)
                if pb is None:
                    raise RuntimeError("missing parent " + parent)
                b.parent = pb
            return b

        B("root", (0, 0, 0.001), (0, 0, 0.05))
        B("pelvis", (0, 0, 0.92), (0, 0, 1.00), parent="root")
        B("spine_01", (0, 0, 0.98), (0, 0, 1.08), parent="pelvis")
        B("spine_02", (0, 0, 1.08), (0, 0, 1.22), parent="spine_01")
        B("chest", (0, 0, 1.22), (0, 0, 1.36), parent="spine_02")
        B("neck", (0, 0, 1.36), (0, 0, 1.47), parent="chest")
        B("head", (0, 0, 1.47), (0, 0, 1.62), parent="neck")

        # face / eye / brow bones
        B("eye_l", (-0.045, -0.05, 1.575), (-0.045, -0.16, 1.575), parent="head")
        B("eye_r", (0.045, -0.05, 1.575), (0.045, -0.16, 1.575), parent="head")
        B("brow_l", (-0.058, -0.055, 1.612), (-0.058, -0.10, 1.612), parent="head")
        B("brow_r", (0.058, -0.055, 1.612), (0.058, -0.10, 1.612), parent="head")
        B("lid_l", (-0.045, -0.062, 1.622), (-0.045, -0.115, 1.614), parent="head")
        B("lid_r", (0.045, -0.062, 1.622), (0.045, -0.115, 1.614), parent="head")
        B("jaw", (0.0, -0.02, 1.47), (0.0, -0.075, 1.425), parent="head")
        B("tongue", (0.0, -0.045, 1.455), (0.0, -0.095, 1.45), parent="jaw")

        # arms
        for side, sgn in (("l", -1.0), ("r", 1.0)):
            B("clavicle_" + side, (0.065 * sgn, 0.0, 1.35), (0.18 * sgn, 0.0, 1.33), parent="chest")
            B("upper_arm_" + side, (0.18 * sgn, 0.0, 1.33), (0.225 * sgn, 0.0, 1.08), parent="clavicle_" + side)
            B("lower_arm_" + side, (0.225 * sgn, 0.0, 1.08), (0.245 * sgn, 0.0, 0.905), parent="upper_arm_" + side)
            B("hand_" + side, (0.245 * sgn, 0.0, 0.905), (0.245 * sgn, -0.115, 0.845), parent="lower_arm_" + side)
            # 4 fingers (fan along X; index toward midline)
            for i in range(4):
                fx = sgn * (0.215 + 0.019 * i)
                src = "hand_" + side
                B(f"finger_{i}_{side}_1", (fx, -0.115, 0.845), (fx, -0.185, 0.812), parent=src)
                B(f"finger_{i}_{side}_2", (fx, -0.185, 0.812), (fx, -0.245, 0.792), parent=f"finger_{i}_{side}_1")
                B(f"finger_{i}_{side}_3", (fx, -0.245, 0.792), (fx, -0.292, 0.780), parent=f"finger_{i}_{side}_2")
            # thumb (toward midline)
            tx = sgn * 0.223
            B("thumb_" + side + "_1", (tx, -0.095, 0.840), (tx, -0.150, 0.805), parent="hand_" + side)
            B("thumb_" + side + "_2", (tx, -0.150, 0.805), (tx, -0.200, 0.790), parent="thumb_" + side + "_1")
            B("thumb_" + side + "_3", (tx, -0.200, 0.790), (tx, -0.238, 0.782), parent="thumb_" + side + "_2")

        # legs
        for side, sgn in (("l", -1.0), ("r", 1.0)):
            B("thigh_" + side, (0.115 * sgn, 0.0, 0.92), (0.115 * sgn, 0.0, 0.50), parent="pelvis")
            B("shin_" + side, (0.115 * sgn, 0.0, 0.50), (0.115 * sgn, 0.0, 0.11), parent="thigh_" + side)
            B("foot_" + side, (0.115 * sgn, 0.0, 0.11), (0.115 * sgn, -0.115, 0.055), parent="shin_" + side)
            B("toe_" + side, (0.115 * sgn, -0.115, 0.055), (0.115 * sgn, -0.215, 0.028), parent="foot_" + side)

        bpy.ops.object.mode_set(mode="OBJECT")
    return arm_obj


# ---------------------------------------------------------------- helpers
SEG = {
    0: dict(body=44, head=40, limb=32, finger=16),
    1: dict(body=32, head=32, limb=24, finger=12),
    2: dict(body=20, head=24, limb=14, finger=7),
}
SUBLEVEL = {0: 2, 1: 2, 2: 0}


def make_obj(kind, kwargs, loc, rot=None, scale=None):
    ops = {
        "sphere": bpy.ops.mesh.primitive_uv_sphere_add,
        "cone": bpy.ops.mesh.primitive_cone_add,
        "cylinder": bpy.ops.mesh.primitive_cylinder_add,
        "box": bpy.ops.mesh.primitive_cube_add,
        "torus": bpy.ops.mesh.primitive_torus_add,
    }
    op = ops[kind]
    op(**kwargs)
    o = bpy.context.active_object
    o.location = loc
    bpy.context.view_layer.objects.active = o
    if rot is not None:
        o.rotation_euler = rot
    if scale is not None:
        o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return o


def capsule_between(p0, p1, radius, radial=16, cap=6):
    o = geom_utils.capsule_mesh_from_points(p0, p1, radius, radial=max(radial, 8), caps=max(cap, 4))
    return o


def assign_rigid(obj, bone_name):
    grp = obj.vertex_groups.new(name=bone_name)
    grp.add(range(len(obj.data.vertices)), 1.0, "REPLACE")


def distance_weights(obj, segs, radii, extra_weights=None, cap=8):
    """segs = list of (name, head(Vector), tail(Vector)); radii = dict."""
    verts = obj.data.vertices
    n = len(verts)
    if n == 0:
        return
    V = np.array([(v.co.x, v.co.y, v.co.z) for v in verts], dtype=float)
    W = np.zeros((n, len(segs)), dtype=float)
    for j, (name, h, t) in enumerate(segs):
        a = np.array([h.x, h.y, h.z])
        b = np.array([t.x, t.y, t.z])
        ab = b - a
        ab2 = np.dot(ab, ab)
        rel = V - a
        t = (rel[:, 0] * ab[0] + rel[:, 1] * ab[1] + rel[:, 2] * ab[2]) / ab2
        t = np.clip(t, 0.0, 1.0)
        proj = a[None, :] + t[:, None] * ab[None, :]
        d = np.sqrt(np.sum((V - proj) ** 2, axis=1))
        r = radii.get(name, 0.12)
        W[:, j] = np.maximum(0.0, (r - d) / r) ** 2
    # region overrides
    if extra_weights:
        for bone_name, func, weight in extra_weights:
            extra = np.array([weight if func(v) else 0.0 for v in V], dtype=float)
            j = [k for k, s in enumerate(segs) if s[0] == bone_name]
            if j:
                W[:, j[0]] = np.maximum(W[:, j[0]], 0.0) + extra
    total = W.sum(axis=1)
    normalized = np.zeros_like(W)
    for i in range(n):
        if total[i] > 0:
            for j in range(W.shape[1]):
                if W[i, j] > 0:
                    normalized[i, j] = W[i, j] / total[i]
    # cap
    for i in range(n):
        w = normalized[i]
        if np.count_nonzero(w) > cap:
            idx = np.argsort(w)[::-1][:cap]
            keep = np.zeros(W.shape[1])
            keep[idx] = w[idx]
            s2 = keep.sum()
            if s2 > 0:
                keep /= s2
            normalized[i] = keep
    # assign
    groups = {}
    for j, (name, h, t) in enumerate(segs):
        grp = obj.vertex_groups.get(name)
        if grp is None:
            grp = obj.vertex_groups.new(name=name)
        groups[name] = grp
    for i in range(n):
        for j, (name, h, t) in enumerate(segs):
            w = normalized[i, j]
            if w > 0:
                groups[name].add([i], float(w), "REPLACE")



def distance_weights_range(mesh_obj, first, last, segs, radii, extra_weights=None, cap=8):
    """Assign distance-based weights to a vertex range of a mesh (in-place via vertex groups)."""
    import numpy as np
    verts = [mesh_obj.data.vertices[i] for i in range(first, last)]
    n = len(verts)
    if n == 0:
        return
    V = np.array([(v.co.x, v.co.y, v.co.z) for v in verts], dtype=float)
    W = np.zeros((n, len(segs)), dtype=float)
    for j, (name, h, t) in enumerate(segs):
        a = np.array([h.x, h.y, h.z])
        b = np.array([t.x, t.y, t.z])
        ab = b - a
        ab2 = np.dot(ab, ab)
        rel = V - a
        t_t = (rel[:, 0] * ab[0] + rel[:, 1] * ab[1] + rel[:, 2] * ab[2]) / ab2
        t_t = np.clip(t_t, 0.0, 1.0)
        proj = a[None, :] + t_t[:, None] * ab[None, :]
        d = np.sqrt(np.sum((V - proj) ** 2, axis=1))
        r = radii.get(name, 0.12)
        W[:, j] = np.maximum(0.0, (r - d) / r) ** 2
    if extra_weights:
        for bone_name, func, weight in extra_weights:
            extra = np.array([weight if func(v) else 0.0 for v in V], dtype=float)
            j = [k for k, s in enumerate(segs) if s[0] == bone_name]
            if j:
                W[:, j[0]] = np.maximum(W[:, j[0]], 0.0) + extra
    total = W.sum(axis=1)
    normalized = np.zeros_like(W)
    for i in range(n):
        if total[i] > 0:
            for j in range(W.shape[1]):
                if W[i, j] > 0:
                    normalized[i, j] = W[i, j] / total[i]
    for i in range(n):
        w = normalized[i]
        if np.count_nonzero(w) > cap:
            idx = np.argsort(w)[::-1][:cap]
            keep = np.zeros(W.shape[1])
            keep[idx] = w[idx]
            s2 = keep.sum()
            if s2 > 0:
                keep /= s2
            normalized[i] = keep
    # assign
    groups = {}
    for j, (name, h, t) in enumerate(segs):
        grp = mesh_obj.vertex_groups.get(name)
        if grp is None:
            grp = mesh_obj.vertex_groups.new(name=name)
        groups[name] = grp
    for i in range(n):
        for j, (name, h, t) in enumerate(segs):
            w = normalized[i, j]
            if w > 0:
                groups[name].add([first + i], float(w), "REPLACE")


def shape_mouth_keys(mesh):
    """Create shape keys targeted at the lip/mouth region.

    Region: z in [1.485, 1.556], |x| < 0.058, y in [-0.115, -0.045].
    """
    n_verts = len(mesh.vertices)
    base = np.array([(v.co.x, v.co.y, v.co.z) for v in mesh.vertices], dtype=float)
    region = (
        (base[:, 2] >= 1.485) & (base[:, 2] <= 1.556)
        & (np.abs(base[:, 0]) < 0.058) & (base[:, 1] >= -0.115) & (base[:, 1] <= -0.045)
    )
    idx = set(np.nonzero(region)[0].tolist())
    if len(idx) == 0:
        return

    # ensure basis (1st call creates Basis)
    if mesh.shape_keys is None or len(mesh.shape_keys.key_blocks) == 0:
        obj_active = bpy.context.view_layer.objects.active
        bpy.ops.object.shape_key_add(from_mix=False)
    # make sure we have a Basis: iterate until at least 1 key exists
    # (first call above should create Basis)

    def add_key(name, transform):
        bpy.ops.object.shape_key_add(from_mix=False)
        key_blocks = mesh.shape_keys.key_blocks
        kb = key_blocks[len(key_blocks) - 1]
        kb.name = name
        points = kb.points
        for i in range(n_verts):
            if i in idx:
                p = transform(base[i])
                points[i].co = Vector(p)

    def smile(co):
        p = co.copy()
        if 0.015 < abs(p[0]) < 0.030:
            p[2] += 0.009
        return p
    add_key("smile", smile)

    def frown(co):
        p = co.copy()
        if 0.015 < abs(p[0]) < 0.030:
            p[2] -= 0.007
        return p
    add_key("frown", frown)

    def smirk(co):
        p = co.copy()
        if -0.030 < p[0] < -0.010:
            p[2] += 0.006
        return p
    add_key("smirk", smirk)

    def pucker(co):
        p = co.copy()
        p[0] *= 0.70
        p[1] += 0.006
        return p
    add_key("pucker", pucker)

    def wide(co):
        p = co.copy()
        p[0] *= 1.32
        return p
    add_key("wide", wide)

    def funnel(co):
        p = co.copy()
        p[0] *= 0.82
        p[1] += 0.004
        return p
    add_key("funnel", funnel)


# ---------------------------------------------------------------- materials
def make_materials():
    """Create the 8 shared materials."""
    mats = {}

    def mk(name, base_color, rough, metallic, emissive_color=None, emissive_strength=0.0):
        mat = bpy.data.materials.get(name)
        if mat is None:
            mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        out.location = (240, 0)
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.location = (0, 0)
        bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
        bsdf.inputs["Roughness"].default_value = rough
        bsdf.inputs["Metallic"].default_value = metallic
        if emissive_color is not None:
            bsdf.inputs["Emission Color"].default_value = (*emissive_color, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emissive_strength
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        mats[name] = mat
        return mat

    # Skin: warm tan
    mk("Mat_Skin", (0.72, 0.50, 0.40), 0.55, 0.0)
    # Cloth: dark slate
    mk("Mat_Cloth", (0.13, 0.15, 0.19), 0.92, 0.0)
    # Armor: gunmetal
    mk("Mat_Armor", (0.24, 0.26, 0.30), 0.38, 0.72)
    # Cyber: teal gunmetal
    mk("Mat_Cyber", (0.16, 0.30, 0.33), 0.30, 0.80, (0.05, 0.60, 0.70), 0.55)
    # Glow: teal emissive (full emissive, near-black base)
    mk("Mat_Glow", (0.02, 0.05, 0.06), 0.35, 0.0, (0.15, 0.90, 1.00), 6.0)
    # Metal: neutral bright metal
    mk("Mat_Metal", (0.55, 0.57, 0.60), 0.28, 0.9)
    # White: teeth/eye whites
    mk("Mat_White", (0.90, 0.90, 0.88), 0.45, 0.0)
    # Dark: mouth interior, hair, brows, caps
    mk("Mat_Dark", (0.06, 0.06, 0.075), 0.85, 0.05)
    return mats


# ---------------------------------------------------------------- build parts
def add_sphere(loc, scale, name, mat, subdiv=None, smooth=True):
    seg = subdiv or 0
    if seg:
        n = 2 * seg + 8
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, segments=2 * seg + 8, ring_count=seg + 4, location=loc, scale=scale)
    else:
        bpy.ops.mesh.primitive_uv_sphere_add(radius=1.0, segments=32, ring_count=16, location=loc, scale=scale)
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.ops.object.shade_smooth()
    return o


def add_box(loc, scale, name, mat, round_loc=None, rot=None):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc, scale=scale, rotation=rot)
    o = bpy.context.active_object
    o.name = name
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.ops.object.shade_smooth()
    return o





def apply_subsurf(obj, level):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    if level > 0:
        bpy.ops.object.modifier_add(type="SUBSURF")
        mod = bpy.context.active_object.modifiers[-1]
        mod.levels = level
        mod.render_levels = level
        bpy.ops.object.modifier_apply()
    bpy.ops.object.shade_smooth()
    obj.select_set(False)


def build_lod(lod, arm, scene, mats):
    parts = []  # (name, object, material_name, weight_mode, bone_or_segs)

    seg = SEG[lod]
    for side, sgn in (("l", -1.0), ("r", 1.0)):
        # upper arm
        o = capsule_between(Vector((0.185 * sgn, 0.0, 1.335)), Vector((0.2225 * sgn, 0.0, 1.10)), 0.068, radial=seg["limb"], cap=6)
        o.name = f"part_upper_arm_{side}"
        apply_subsurf(o, SUBLEVEL[lod])
        parts.append((o.name, o, "Mat_Skin", "skin", None))
        # forearm
        o = capsule_between(Vector((0.2225 * sgn, 0.0, 1.10)), Vector((0.245 * sgn, 0.0, 0.905)), 0.058, radial=seg["limb"], cap=6)
        o.name = f"part_forearm_{side}"
        apply_subsurf(o, SUBLEVEL[lod])
        parts.append((o.name, o, "Mat_Skin", "skin", None))
        # hand (flattened sphere)
        o = make_obj("sphere", dict(radius=1.0, segments=seg["limb"], ring_count=seg["limb"] // 2 + 4),
                     Vector((0.245 * sgn, -0.055, 0.858)), scale=(0.058, 0.085, 0.044))
        o.name = f"part_hand_{side}"
        parts.append((o.name, o, "Mat_Skin", "skin", None))
        # 4 fingers
        for i in range(4):
            fx = sgn * (0.215 + 0.019 * i)
            o = capsule_between(Vector((fx, -0.115, 0.845)), Vector((fx, -0.190, 0.812)), 0.0165, radial=seg["finger"], cap=3)
            o.name = f"part_finger_{i}_{side}_a"
            apply_subsurf(o, 0)
            parts.append((o.name, o, "Mat_Skin", "skin", None))
            o = capsule_between(Vector((fx, -0.190, 0.812)), Vector((fx, -0.243, 0.792)), 0.0150, radial=seg["finger"], cap=3)
            o.name = f"part_finger_{i}_{side}_b"
            apply_subsurf(o, 0)
            parts.append((o.name, o, "Mat_Skin", "skin", None))
            o = capsule_between(Vector((fx, -0.243, 0.792)), Vector((fx, -0.288, 0.782)), 0.0135, radial=seg["finger"], cap=3)
            o.name = f"part_finger_{i}_{side}_c"
            apply_subsurf(o, 0)
            parts.append((o.name, o, "Mat_Skin", "skin", None))
        # thumb
        tx = sgn * 0.223
        o = capsule_between(Vector((tx, -0.095, 0.840)), Vector((tx, -0.152, 0.805)), 0.019, radial=seg["finger"], cap=3)
        o.name = f"part_thumb_{side}_a"
        apply_subsurf(o, 0)
        parts.append((o.name, o, "Mat_Skin", "skin", None))
        o = capsule_between(Vector((tx, -0.152, 0.805)), Vector((tx, -0.203, 0.789)), 0.017, radial=seg["finger"], cap=3)
        o.name = f"part_thumb_{side}_b"
        apply_subsurf(o, 0)
        parts.append((o.name, o, "Mat_Skin", "skin", None))
        o = capsule_between(Vector((tx, -0.203, 0.789)), Vector((tx, -0.238, 0.780)), 0.015, radial=seg["finger"], cap=3)
        o.name = f"part_thumb_{side}_c"
        apply_subsurf(o, 0)
        parts.append((o.name, o, "Mat_Skin", "skin", None))
        # thigh
        o = capsule_between(Vector((0.115 * sgn, 0.0, 0.905)), Vector((0.115 * sgn, 0.0, 0.50)), 0.092, radial=seg["limb"], cap=6)
        o.name = f"part_thigh_{side}"
        apply_subsurf(o, SUBLEVEL[lod])
        parts.append((o.name, o, "Mat_Skin", "skin", None))
        # shin
        o = capsule_between(Vector((0.115 * sgn, 0.0, 0.50)), Vector((0.115 * sgn, 0.0, 0.11)), 0.057, radial=seg["limb"], cap=6)
        o.name = f"part_shin_{side}"
        apply_subsurf(o, SUBLEVEL[lod])
        parts.append((o.name, o, "Mat_Skin", "skin", None))
        # foot
        o = make_obj("sphere", dict(radius=1.0, segments=seg["limb"], ring_count=seg["limb"] // 2 + 4),
                     Vector((0.115 * sgn, -0.055, 0.050)), scale=(0.048, 0.095, 0.045))
        o.name = f"part_foot_{side}"
        parts.append((o.name, o, "Mat_Skin", "skin", None))
        o = make_obj("sphere", dict(radius=1.0, segments=seg["limb"], ring_count=seg["limb"] // 2 + 4),
                     Vector((0.115 * sgn, -0.125, 0.038)), scale=(0.042, 0.062, 0.034))
        o.name = f"part_toe_{side}"
        parts.append((o.name, o, "Mat_Skin", "skin", None))
        # shoulder
        o = make_obj("sphere", dict(radius=1.0, segments=seg["limb"], ring_count=seg["limb"] // 2 + 4),
                     Vector((0.185 * sgn, 0.0, 1.335)), scale=(0.088, 0.082, 0.085))
        o.name = f"part_shoulder_{side}"
        parts.append((o.name, o, "Mat_Skin", "skin", None))

    # torso
    o = make_obj("sphere", dict(radius=1.0, segments=seg["body"], ring_count=seg["body"] // 2 + 4),
                 Vector((0, 0, 1.27)), scale=(0.222, 0.108, 0.16))
    o.name = "part_chest_top"
    apply_subsurf(o, SUBLEVEL[lod])
    parts.append(("part_chest_top", o, "Mat_Skin", "skin", None))
    o = make_obj("sphere", dict(radius=1.0, segments=seg["body"], ring_count=seg["body"] // 2 + 4),
                 Vector((0, 0, 1.17)), scale=(0.205, 0.095, 0.135))
    o.name = "part_chest_low"
    apply_subsurf(o, SUBLEVEL[lod])
    parts.append(("part_chest_low", o, "Mat_Skin", "skin", None))
    o = make_obj("sphere", dict(radius=1.0, segments=seg["body"], ring_count=seg["body"] // 2 + 4),
                 Vector((0, 0, 1.03)), scale=(0.162, 0.088, 0.105))
    o.name = "part_waist"
    apply_subsurf(o, SUBLEVEL[lod])
    parts.append(("part_waist", o, "Mat_Skin", "skin", None))
    o = make_obj("sphere", dict(radius=1.0, segments=seg["body"], ring_count=seg["body"] // 2 + 4),
                 Vector((0, 0, 0.90)), scale=(0.190, 0.110, 0.115))
    o.name = "part_pelvis"
    apply_subsurf(o, SUBLEVEL[lod])
    parts.append(("part_pelvis", o, "Mat_Skin", "skin", None))
    # neck
    o = make_obj("cylinder", dict(radius=0.052, depth=0.13, vertices=seg["limb"]),
                 Vector((0, 0, 1.42)))
    o.name = "part_neck"
    apply_subsurf(o, SUBLEVEL[lod])
    parts.append(("part_neck", o, "Mat_Skin", "skin", None))

    # jaw shell (chin)
    o = make_obj("sphere", dict(radius=1.0, segments=seg["head"], ring_count=seg["head"] // 2 + 4),
                 Vector((0, -0.035, 1.505)), scale=(0.058, 0.060, 0.052))
    o.name = "part_jaw"
    parts.append(("part_jaw", o, "Mat_Skin", "rigid", "jaw"))

    # head shell (skull)
    o = make_obj("sphere", dict(radius=1.0, segments=seg["head"], ring_count=seg["head"] // 2 + 4),
                 Vector((0, 0, 1.588)), scale=(0.092, 0.095, 0.108))
    o.name = "part_head"
    apply_subsurf(o, SUBLEVEL[lod])
    parts.append(("part_head", o, "Mat_Skin", "skin_head", None))

    # nose
    o = make_obj("cone", dict(radius1=0.014, radius2=0.001, depth=0.040, vertices=8),
                 Vector((0, -0.095, 1.575)), rot=(math.radians(88.0), 0, 0), scale=(1.0, 0.45, 1.0))
    o.name = "part_nose"
    parts.append(("part_nose", o, "Mat_Skin", "rigid", "head"))

    # ears
    for sgn in (-1.0, 1.0):
        o = make_obj("sphere", dict(radius=1.0, segments=10, ring_count=6),
                     Vector((0.092 * sgn, 0.0, 1.560)), scale=(0.016, 0.030, 0.042))
        o.name = f"part_ear_{sgn}"
        parts.append((o.name, o, "Mat_Skin", "rigid", "head"))

    # brows (rigid to brow bones)
    for side, sgn in (("l", -1.0), ("r", 1.0)):
        o = make_obj("box", dict(size=1.0),
                     Vector((0.058 * sgn, -0.097, 1.618)), rot=(0, 0.06 * sgn, 0), scale=(0.045, 0.010, 0.020))
        o.name = f"part_brow_{side}"
        parts.append((o.name, o, "Mat_Dark", "rigid", f"brow_{side}"))

    # eye whites + glow iris (rigid to eye bones)
    for side, sgn in (("l", -1.0), ("r", 1.0)):
        o = make_obj("sphere", dict(radius=1.0, segments=12, ring_count=8),
                     Vector((0.045 * sgn, -0.085, 1.602)), scale=(0.021, 0.021, 0.019))
        o.name = f"part_eye_{side}"
        parts.append((o.name, o, "Mat_White", "rigid", f"eye_{side}"))
        o = make_obj("sphere", dict(radius=1.0, segments=12, ring_count=8),
                     Vector((0.045 * sgn, -0.093, 1.606)), scale=(0.0115, 0.009, 0.011))
        o.name = f"part_iris_{side}"
        parts.append((o.name, o, "Mat_Glow", "rigid", f"eye_{side}"))

    # eyelids (rigid to lid bones)
    for side, sgn in (("l", -1.0), ("r", 1.0)):
        o = make_obj("sphere", dict(radius=1.0, segments=12, ring_count=8),
                     Vector((0.045 * sgn, -0.092, 1.610)), scale=(0.024, 0.052, 0.011))
        o.name = f"part_lid_{side}"
        parts.append((o.name, o, "Mat_Skin", "rigid", f"lid_{side}"))

    # mouth interior disc (rigid to head)
    o = make_obj("sphere", dict(radius=1.0, segments=10, ring_count=6),
                 Vector((0, -0.072, 1.545)), scale=(0.040, 0.012, 0.022))
    o.name = "part_mouth_interior"
    parts.append(("part_mouth_interior", o, "Mat_Dark", "rigid", "head"))

    # upper teeth (rigid to head)
    o = make_obj("box", dict(size=1.0),
                 Vector((0, -0.088, 1.540)), scale=(0.050, 0.012, 0.014))
    o.name = "part_teeth_upper"
    parts.append(("part_teeth_upper", o, "Mat_White", "rigid", "head"))

    # lower teeth (rigid to jaw)
    o = make_obj("box", dict(size=1.0),
                 Vector((0, -0.088, 1.512)), scale=(0.048, 0.012, 0.012))
    o.name = "part_teeth_lower"
    parts.append(("part_teeth_lower", o, "Mat_White", "rigid", "jaw"))

    # tongue (rigid to jaw)
    o = make_obj("sphere", dict(radius=1.0, segments=10, ring_count=6),
                 Vector((0, -0.062, 1.500)), scale=(0.030, 0.044, 0.014))
    o.name = "part_tongue"
    parts.append(("part_tongue", o, "Mat_Skin", "rigid", "jaw"))

    # ear implant (right ear, small metal piece + glow dot)
    o = make_obj("box", dict(size=1.0),
                 Vector((0.098, -0.010, 1.562)), scale=(0.006, 0.022, 0.020))
    o.name = "part_ear_implant"
    parts.append(("part_ear_implant", o, "Mat_Metal", "rigid", "head"))

    # hair spikes (rigid to head)
    for i, (hx, hy, hz, hscale) in enumerate([(-0.035, -0.015, 1.700, (0.014, 0.050, 1.0)),
                                              (0.000, -0.020, 1.715, (0.016, 0.058, 1.15)),
                                              (0.040, -0.012, 1.700, (0.013, 0.048, 0.95)),
                                              (-0.060, 0.010, 1.690, (0.011, 0.040, 0.8)),
                                              (0.062, 0.012, 1.690, (0.011, 0.042, 0.8))]):
        o = make_obj("cone", dict(radius1=0.011, radius2=0.003, depth=0.055, vertices=6),
                     Vector((hx, hy, hz)), scale=hscale, rot=(0, 0.18 * (i - 2), 0))
        o.name = f"part_hair_{i}"
        parts.append((o.name, o, "Mat_Dark", "rigid", "head"))

    # shoulder pads
    for side, sgn in (("l", -1.0), ("r", 1.0)):
        o = make_obj("sphere", dict(radius=1.0, segments=seg["limb"], ring_count=seg["limb"] // 2 + 4),
                     Vector((0.185 * sgn, 0.0, 1.365)), scale=(0.098, 0.092, 0.068))
        o.name = f"part_shoulder_pad_{side}"
        apply_subsurf(o, 1)
        parts.append((o.name, o, "Mat_Armor", "skin", None))

    # chest plate
    o = make_obj("box", dict(size=1.0),
                 Vector((0, -0.085, 1.265)), rot=(math.radians(-8.0), 0, 0), scale=(0.300, 0.048, 0.210))
    o.name = "part_chest_plate"
    apply_bevel_apply(o, 0.014)
    parts.append(("part_chest_plate", o, "Mat_Armor", "skin", None))

    # chest core glow
    o = make_obj("box", dict(size=1.0),
                 Vector((0, -0.120, 1.262)), rot=(math.radians(-8.0), 0, 0), scale=(0.062, 0.018, 0.155))
    o.name = "part_chest_glow"
    parts.append(("part_chest_glow", o, "Mat_Glow", "rigid", "chest"))

    # belt
    o = make_obj("box", dict(size=1.0),
                 Vector((0, 0, 0.878)), scale=(0.300, 0.135, 0.038))
    o.name = "part_belt"
    apply_bevel_apply(o, 0.006)
    parts.append(("part_belt", o, "Mat_Armor", "skin", None))

    # waste pack
    o = make_obj("box", dict(size=1.0),
                 Vector((0, 0.102, 1.00)), scale=(0.170, 0.070, 0.140))
    o.name = "part_waist_pack"
    apply_bevel_apply(o, 0.012)
    parts.append(("part_waist_pack", o, "Mat_Armor", "skin", None))

    # waist glow pouch
    o = make_obj("box", dict(size=1.0),
                 Vector((0.105, 0.100, 0.975)), scale=(0.045, 0.040, 0.105))
    o.name = "part_waist_glow"
    parts.append(("part_waist_glow", o, "Mat_Glow", "skin", None))

    # pants (thighs/shins sleeves)
    for side, sgn in (("l", -1.0), ("r", 1.0)):
        o = capsule_between(Vector((0.115 * sgn, 0.0, 0.905)), Vector((0.115 * sgn, 0.0, 0.48)), 0.098,
                            radial=seg["limb"], cap=6)
        o.name = f"part_pants_upper_{side}"
        apply_subsurf(o, SUBLEVEL[lod])
        parts.append((o.name, o, "Mat_Cloth", "skin", None))
        o = capsule_between(Vector((0.115 * sgn, 0.0, 0.50)), Vector((0.115 * sgn, 0.0, 0.13)), 0.066,
                            radial=seg["limb"], cap=6)
        o.name = f"part_pants_lower_{side}"
        apply_subsurf(o, SUBLEVEL[lod])
        parts.append((o.name, o, "Mat_Cloth", "skin", None))
        # boots
        o = make_obj("box", dict(size=1.0),
                     Vector((0.115 * sgn, -0.045, 0.055)), scale=(0.105, 0.195, 0.068))
        o.name = f"part_boot_{side}"
        apply_bevel_apply(o, 0.018)
        parts.append((o.name, o, "Mat_Cloth", "skin", None))
        o = make_obj("box", dict(size=1.0),
                     Vector((0.115 * sgn, -0.150, 0.040)), scale=(0.093, 0.080, 0.052))
        o.name = f"part_boot_toe_{side}"
        apply_bevel_apply(o, 0.012)
        parts.append((o.name, o, "Mat_Armor", "skin", None))
        o = make_obj("box", dict(size=1.0),
                     Vector((0.115 * sgn, -0.055, 0.022)), scale=(0.105, 0.215, 0.025))
        o.name = f"part_boot_sole_{side}"
        parts.append((o.name, o, "Mat_Dark", "skin", None))
        # knee pad
        o = make_obj("sphere", dict(radius=1.0, segments=10, ring_count=6),
                     Vector((0.115 * sgn, -0.062, 0.495)), scale=(0.072, 0.032, 0.062))
        o.name = f"part_knee_{side}"
        parts.append((o.name, o, "Mat_Armor", "skin", None))

    # cybernetic left forearm
    o = capsule_between(Vector((-0.2225, 0.0, 1.105)), Vector((-0.245, 0.0, 0.905)), 0.074,
                        radial=seg["limb"], cap=6)
    o.name = "part_cyber_forearm"
    apply_subsurf(o, 1)
    parts.append(("part_cyber_forearm", o, "Mat_Cyber", "skin", None))
    # cyber elbow
    o = make_obj("sphere", dict(radius=1.0, segments=10, ring_count=6),
                 Vector((-0.2225, 0.0, 1.099)), scale=(0.080, 0.080, 0.080))
    o.name = "part_cyber_elbow"
    parts.append(("part_cyber_elbow", o, "Mat_Cyber", "skin", None))
    # glow rings
    for z, r in ((1.055, 0.077), (0.975, 0.077)):
        o = make_obj("cylinder", dict(radius=r, depth=0.018, vertices=20),
                     Vector((-0.2225 if z > 1.0 else -0.245, 0.0, z)), scale=(1.0, 1.0, 1.0))
        o.name = f"part_cyber_ring_{z}"
        parts.append((o.name, o, "Mat_Glow", "skin", None))

    # blade (left armor, along forward-down)
    o = make_obj("box", dict(size=1.0),
                 Vector((-0.245, -0.035, 0.985)), rot=(math.radians(-18.0), 0, 0),
                 scale=(0.012, 0.095, 0.440))
    o.name = "part_blade"
    apply_bevel_apply(o, 0.004)
    parts.append(("part_blade", o, "Mat_Metal", "skin", None))
    o = make_obj("box", dict(size=1.0),
                 Vector((-0.245, -0.075, 0.985)), rot=(math.radians(-18.0), 0, 0),
                 scale=(0.012, 0.015, 0.390))
    o.name = "part_blade_edge"
    parts.append(("part_blade_edge", o, "Mat_Glow", "skin", None))

    # right wrist emitter (rigid to hand_r)
    o = make_obj("cylinder", dict(radius=0.040, depth=0.045, vertices=20),
                 Vector((0.245, -0.055, 0.885)), rot=(math.radians(90.0), 0, 0))
    o.name = "part_emitter_base"
    parts.append(("part_emitter_base", o, "Mat_Metal", "rigid", "hand_r"))
    o = make_obj("cylinder", dict(radius=0.016, depth=0.115, vertices=16),
                 Vector((0.245, -0.110, 0.885)), rot=(math.radians(90.0), 0, 0))
    o.name = "part_emitter_rod"
    parts.append(("part_emitter_rod", o, "Mat_Metal", "rigid", "hand_r"))
    o = make_obj("cylinder", dict(radius=0.017, depth=0.025, vertices=16),
                 Vector((0.245, -0.152, 0.885)), rot=(math.radians(90.0), 0, 0))
    o.name = "part_emitter_core"
    parts.append(("part_emitter_core", o, "Mat_Glow", "rigid", "hand_r"))

    # power cell (rigid to hand_r, behind emitter)
    o = make_obj("box", dict(size=1.0),
                 Vector((0.245, 0.035, 0.885)), scale=(0.045, 0.075, 0.040))
    o.name = "part_cell_body"
    apply_bevel_apply(o, 0.006)
    parts.append(("part_cell_body", o, "Mat_Metal", "rigid", "hand_r"))
    o = make_obj("box", dict(size=1.0),
                 Vector((0.245, 0.035, 0.892)), scale=(0.048, 0.020, 0.025))
    o.name = "part_cell_core"
    parts.append(("part_cell_core", o, "Mat_Glow", "rigid", "hand_r"))

    # beacon drone (rigid to pelvis)
    o = make_obj("sphere", dict(radius=1.0, segments=12, ring_count=8),
                 Vector((0.17, 0.09, 0.86)), scale=(0.026, 0.026, 0.026))
    o.name = "part_beacon_body"
    parts.append(("part_beacon_body", o, "Mat_Metal", "rigid", "pelvis"))
    o = make_obj("sphere", dict(radius=1.0, segments=10, ring_count=6),
                 Vector((0.17, 0.063, 0.86)), scale=(0.010, 0.010, 0.009))
    o.name = "part_beacon_eye"
    parts.append(("part_beacon_eye", o, "Mat_Glow", "rigid", "pelvis"))

    # ---- weight + material + join ----
    # collect segments from the skeleton (built above) for distance weights
    def get_segs():
        import rig_defs
        segs = []
        for name, (h, t) in rig_defs.BONES.items():
            if name in ("eye_l", "eye_r", "brow_l", "brow_r", "lid_l", "lid_r", "tongue"):
                continue
            segs.append((name, Vector(h), Vector(t)))
        # include finger/thumb bones
        for side, sgn in (("l", -1.0), ("r", 1.0)):
            for i in range(4):
                fx = sgn * (0.215 + 0.019 * i)
                segs.append((f"finger_{i}_{side}_1", Vector((fx, -0.115, 0.845)), Vector((fx, -0.185, 0.812))))
                segs.append((f"finger_{i}_{side}_2", Vector((fx, -0.185, 0.812)), Vector((fx, -0.245, 0.792))))
                segs.append((f"finger_{i}_{side}_3", Vector((fx, -0.245, 0.792)), Vector((fx, -0.290, 0.782))))
            tx = sgn * 0.223
            segs.append((f"thumb_{side}_1", Vector((tx, -0.095, 0.840)), Vector((tx, -0.152, 0.805))))
            segs.append((f"thumb_{side}_2", Vector((tx, -0.152, 0.805)), Vector((tx, -0.203, 0.789))))
            segs.append((f"thumb_{side}_3", Vector((tx, -0.203, 0.789)), Vector((tx, -0.238, 0.780))))
        return segs

    segs = get_segs()
    radii = {}
    import rig_defs
    for name, _h, _t in segs:
        radii[name] = rig_defs.RADII.get(name, 0.12)

    # record part vertex ranges before join
    part_ranges = []
    for name, obj, material, mode, extra in parts:
        part_ranges.append((name, mode, extra, len(obj.data.vertices)))

    # join first (all parts); assign materials + join
    objs_to_join = []
    for name, obj, material, mode, extra in parts:
        if len(obj.data.materials) == 0:
            obj.data.materials.append(mats[material])
        objs_to_join.append(obj)

    bpy.context.view_layer.objects.active = objs_to_join[0]
    for o in objs_to_join:
        o.select_set(True)
    bpy.ops.object.join()
    merged = bpy.context.active_object
    merged.name = "Mesh_Character_LOD" + str(lod)

    # weight the joined mesh — per-part vertex ranges (order preserved)
    off = 0
    range_list = []
    for name, mode, extra, n_verts in part_ranges:
        range_list.append((name, off, n_verts, mode, extra))
        off += n_verts
    segs = get_segs()
    radii = {}
    for s_name, _h, _t in segs:
        radii[s_name] = rig_defs.RADII.get(s_name, 0.12)

    for name, off, n_verts, mode, extra in range_list:
        if mode == "rigid":
            grp = None
            for g in merged.vertex_groups:
                if g.name == extra:
                    grp = g
                    break
            if grp is None:
                grp = merged.vertex_groups.new(name=extra)
            grp.add(range(off, off + n_verts), 1.0, "REPLACE")
        elif mode == "skin_head":
            # distance weights + chin region blend to jaw
            chin_region = lambda p: (abs(p[0]) < 0.058) and (p[2] >= 1.485) and (p[2] <= 1.556) and (p[1] >= -0.105) and (p[1] <= -0.045)
            distance_weights_range(merged, off, off + n_verts, segs, radii,
                                   extra_weights=[("jaw", chin_region, 0.6)])
        else:
            distance_weights_range(merged, off, off + n_verts, segs, radii)
    # shape keys for mouth features
    bpy.context.view_layer.objects.active = merged
    merged.select_set(True)
    shape_mouth_keys(merged.data)
    if merged.data.shape_keys is not None:
        for kb in merged.data.shape_keys.key_blocks:
            kb.value = 0.0

    # modifier
    mod = merged.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    # parent mesh to armature so the deformation is applied cleanly
    merged.parent = arm
    merged.matrix_parent_inverse = Matrix.Identity(4)

    merged.select_set(False)
    arm.select_set(False)

    return merged


def main():
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    bpy.ops.wm.read_factory_settings(use_empty=True)

    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    arm = build_skeleton(scene)
    armature = arm

    # materials (shared across LODs)
    mats = make_materials()

    # camera (simple)
    cam_data = bpy.data.cameras.new("CharacterCamera")
    cam = bpy.data.objects.new("CharacterCamera", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (0.9, -1.3, 1.35)
    cam.rotation_euler = (60 * math.radians(1), 0, 42 * math.radians(1))

    # key light (sun)
    ld = bpy.data.lights.new("KeyLight", "SUN")
    ld.energy = 3.0
    obj_ld = bpy.data.objects.new("KeyLight", ld)
    scene.collection.objects.link(obj_ld)
    obj_ld.rotation_euler = (50 * math.radians(1), 0, 135 * math.radians(1))

    for lod in (0, 1, 2):
        build_lod(lod, arm, scene, mats)

    bpy.ops.wm.save_as_mainfile(filepath=OUTPUT)




def apply_bevel_apply(obj, width):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_add(type="BEVEL")
    m = bpy.context.active_object.modifiers[-1]
    m.width = width
    m.segments = 2
    m.limit_method = "ANGLE"
    m.angle_limit = math.radians(25)
    bpy.ops.object.modifier_apply()
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.shade_smooth()
    obj.select_set(False)
