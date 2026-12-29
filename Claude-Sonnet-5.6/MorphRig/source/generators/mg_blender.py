"""Turn a mg_meshlib.Mesh into a Blender mesh object (UVs, materials, skin weights)."""
import bpy
import bmesh
import math
from mathutils import Vector

from mg_params import MATERIALS, MAT
from mg_meshlib import normalize_weights


def material(name, color=(0.8, 0.8, 0.8)):
    m = bpy.data.materials.get(name)
    if not m:
        m = bpy.data.materials.new(name)
        m.diffuse_color = (*color, 1.0)
    return m


PREVIEW = {
    "M_Skin": (0.55, 0.30, 0.20), "M_Suit": (0.035, 0.045, 0.070), "M_Armor": (0.50, 0.52, 0.56),
    "M_Accent": (0.01, 0.55, 0.65), "M_Hair": (0.28, 0.05, 0.015), "M_Eyes": (0.80, 0.80, 0.80),
    "M_Mouth": (0.35, 0.10, 0.10),
}


def to_object(M, name, collection=None, armature=None, sharp_angle=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(p) for p in M.co], [], M.faces)
    me.update()
    if len(me.polygons) != len(M.faces):
        raise RuntimeError("from_pydata dropped faces: %d != %d" % (len(me.polygons), len(M.faces)))
    used = sorted(set(M.mat))
    for mname in MATERIALS:
        me.materials.append(material(mname, PREVIEW[mname]))
    uvl = me.uv_layers.new(name="UVMap")
    data = []
    for poly, uvs, mat, sm in zip(me.polygons, M.uvs, M.mat, M.smooth):
        poly.material_index = mat
        poly.use_smooth = True
    flat = [0.0] * (len(me.loops) * 2)
    for poly, uvs in zip(me.polygons, M.uvs):
        for k, li in enumerate(range(poly.loop_start, poly.loop_start + poly.loop_total)):
            flat[li * 2] = uvs[k][0]
            flat[li * 2 + 1] = uvs[k][1]
    uvl.data.foreach_set("uv", flat)
    # sharp edges: hard surface faces (smooth=False) keep creases above the angle threshold, and the lip contact line
    # is split so the lips' normals are not bent into the mouth cavity (which shades closed lips as parted)
    lip_seam = {MAT["M_Skin"], MAT["M_Mouth"]}
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    for e in bm.edges:
        if len(e.link_faces) == 2:
            a, b = e.link_faces
            hard = (not M.smooth[a.index]) or (not M.smooth[b.index])
            if {M.mat[a.index], M.mat[b.index]} == lip_seam or (hard and a.normal.angle(b.normal, 0.0) > math.radians(34)):
                e.smooth = False
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    (collection or bpy.context.scene.collection).objects.link(ob)
    if armature is not None:
        groups = {}
        for i, w in enumerate(M.w):
            w = normalize_weights(w, 8)
            if not w:
                w = {"root": 1.0}
            for bone, v in w.items():
                g = groups.get(bone)
                if g is None:
                    g = groups[bone] = ob.vertex_groups.new(name=bone)
                g.add([i], v, "REPLACE")
        ob.parent = armature
        mod = ob.modifiers.new("Armature", "ARMATURE")
        mod.object = armature
    return ob


def check_weights(M, bones):
    missing = sorted(set(k for w in M.w for k in w) - set(bones))
    empty = sum(1 for w in M.w if not w)
    mx = max((len(w) for w in M.w), default=0)
    return dict(unknown_bones=missing, unweighted=empty, max_influences=mx)
