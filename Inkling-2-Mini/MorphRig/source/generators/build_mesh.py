#!/usr/bin/env python3
"""Author the Operative's character meshes (skin + costume + props + face).

Ground origin, Z-up, character forward = -Y, character right = +X, 1.80 m.

Usage:
  blender -b --factory-startup -P build_mesh.py -- <lod:0|1|2> <output_blend_or_none>
"""
import bpy
import math
import sys
import numpy as np
from mathutils import Vector, Matrix, Euler

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
LOD = int(argv[0]) if argv else 0
OUTPUT = argv[1] if len(argv) > 1 else None

import build_skeleton_helpers  # noqa: F401 (module sharing)

S = {
    "l": {"s": -1.0, "sign": -1.0},
    "r": {"s": 1.0, "sign": 1.0},
}

SEG = {0: dict(body=56, head=48, finger=18), 1: dict(body=40, head=36, finger=12), 2: dict(body=28, head=28, finger=9)}
SUBLEVEL = {0: 2, 1: 2, 2: 1}
SEG = SEG[LOD]


def make_primitive(kind, kwargs, loc, rot=None, scale=None):
    """Create a primitive mesh and return the object (transformed)."""
    ops = {
        "sphere": bpy.ops.mesh.primitive_uv_sphere_add,
        "capsule": bpy.ops.mesh.primitive_capsule_add,
        "cone": bpy.ops.mesh.primitive_cone_add,
        "cylinder": bpy.ops.mesh.primitive_cylinder_add,
        "box": bpy.ops.mesh.primitive_box_add,
        "torus": bpy.ops.mesh.primitive_torus_add,
    }
    op = ops[kind]
    op(**kwargs)
    o = bpy.context.active_object
    o.location = loc
    if rot is not None:
        o.rotation_euler = rot
    if scale is not None:
        o.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    return o


def apply_subsurf_and_smooth(obj, level):
    if level > 0:
        bpy.ops.object.modifier_add(type="SUBSURF")
        bpy.context.active_object.modifiers["Subsurf"].levels = level
        bpy.ops.object.modifier_apply()
    bpy.ops.object.shade_smooth()


def capsule_between(p0, p1, radius, subdiv=8, radial=16):
    """Create a capsule from p0 to p1 (Vector)."""
    v = p1 - p0
    length = v.length
    mid = (p0 + p1) / 2
    capsule = bpy.ops.mesh.primitive_capsule_add(radius=radius, depth=max(length - radius * 2, 0.001),
                                                 cap_segments=subdiv, ring_count=radial)
    o = bpy.context.active_object if False else bpy.context.active_object
    # primitive_capsule_add with radius/depth: total length = depth + 2*radius
    o.location = mid
    # orient capsule (local Z) onto direction
    direction = v.normalized()
    z_axis = Vector((0, 0, 1))
    axis = z_axis.cross(direction)
    angle = z_axis.angle(direction)
    if axis.length > 1e-6 and angle > 1e-6:
        rot = axis.normalized().rotation_axis(angle)
        o.rotation_euler = rot.to_euler("XYZ")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return o


def weight_rigid(obj, bone_name, amount=1.0):
    """Weight all vertices of object to bone_name with amount 1.0."""
    group = obj.vertex_groups.new(name=bone_name)
    # all vertices
    idx = list(range(len(obj.data.vertices)))
    group.add(idx, amount, "REPLACE")


def distance_weights(obj, bones_data, radii, overrides=None, cap=8):
    """Assign smooth distance-based weights to all vertices.

    bones_data: list of (bone_name, Vector head, Vector tail)
    radii: dict bone_name -> radius (falloff)
    overrides: list of (predicate, bone_name, weight, reduce) tuples
    """
    depsgraph = bpy.context.evaluated_depsgraph_get()
    # gather world-space bone segments
    seg = []
    for name, head, tail in bones_data:
        seg.append((name, head, tail))

    verts = obj.data.vertices
    n = len(verts)
    # for speed, project vertices per bone
    weights = {}
    for v_i, v in enumerate(verts):
        p = obj.matrix_world @ v.co
        w = {}
        for name, h, t in seg:
            d = _dist_point_segment(p, h, t)
            r = radii.get(name, 0.12)
            if d < r:
                w[name] = ((r - d) / r) ** 2
        # regular tie-in override: apply any region overrides
        if overrides:
            for predicate, bone_name, bump, _ in overrides:
                if predicate(p):
                    w[bone_name] = w.get(bone_name, 0.0) * 0.0 + bump
        if w:
            total = sum(w.values())
            if total > 0:
                w = {k: val / total for k, val in w.items()}
            # cap
            items = sorted(w.items(), key=lambda i: -i[1])[:cap]
            w = dict(items)
            tot2 = sum(w.values())
            w = {k: v / tot2 for k, v in w.items()}
        weights[v_i] = w
    # assign
    for bone_name in {b[0] for b in seg}:
        try:
            obj.vertex_groups.new(name=bone_name)
        except RuntimeError:
            pass
    for v_i, w in weights.items():
        if not w:
            continue
        for bone_name, weight in w.items():
            grp = obj.vertex_groups.get(bone_name)
            if grp is None:
                continue
            idx = [v_i]
            grp.add(idx, weight, "REPLACE")
    # remove empty groups
    for grp in list(obj.vertex_groups):
        if len(grp.vertices) == 0:
            obj.vertex_groups.remove(grp)


def _dist_point_segment(p, a, b):
    v = b - a
    w = p - a
    c1 = w.dot(v)
    if c1 <= 0:
        return (p - a).length
    c2 = v.dot(v)
    if c2 <= 0:
        return (p - a).length
    t = c1 / c2
    if t >= 1:
        return (p - b).length
    proj = a + v * t
    return (p - proj).length


def add_region_weight(mesh_obj, predicate, bone_name, weight, reduce=0.3, max_cap=1.0):
    """Add a region-based extra weight (e.g., cheek bone) to vertices matching predicate."""
    verts = mesh_obj.data.vertices
    grp = mesh_obj.vertex_groups.get(bone_name)
    if grp is None:
        grp = mesh_obj.vertex_groups.new(name=bone_name)
    for v in verts:
        p = mesh_obj.matrix_world @ v.co
        if predicate(p):
            # scale down existing head weight, add cheek
            grp.add([v.index], weight, "REPLACE")
    # normalize weights so sum == 1.0: reduce other groups
    # (leave as-is; normalized on next weight pass)


def remove_empty_groups(obj):
    for grp in list(obj.vertex_groups):
        if len(grp.vertices) == 0:
            obj.vertex_groups.remove(grp)


def assign_materials_by_name(obj, material_name):
    pass  # handled at join time


def make_materials():
    pass


def skin_mesh_from_parts(parts):
    """parts: list of (name, object). Merge into a single mesh with material groups."""
    pass


if __name__ == "__main__":
    pass
