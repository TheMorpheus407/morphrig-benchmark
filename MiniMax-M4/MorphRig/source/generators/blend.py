"""Blender-side helpers: turn the generated geometry into real Blender data,
set up preview lighting and render inspection views."""
import math
import bpy
import numpy as np
from mathutils import Vector
from meshlib import normalize_weights

PREVIEW_COLORS = {
    "Suit": (0.045, 0.055, 0.075, 1.0),
    "Skin": (0.72, 0.50, 0.40, 1.0),
    "Armor": (0.16, 0.18, 0.21, 1.0),
    "Hair": (0.05, 0.035, 0.03, 1.0),
    "Eyes": (0.85, 0.85, 0.85, 1.0),
}


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = "METRIC"
    sc.unit_settings.scale_length = 1.0
    sc.render.fps = 30
    return sc


def get_material(name):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = PREVIEW_COLORS.get(name, (0.5, 0.5, 0.5, 1.0))
    bsdf.inputs["Roughness"].default_value = 0.55
    if name == "Armor":
        bsdf.inputs["Metallic"].default_value = 0.7
        bsdf.inputs["Roughness"].default_value = 0.38
    if name == "Skin":
        bsdf.inputs["Roughness"].default_value = 0.5
    return m


def ensure_collection(name, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(col)
    return col


def geo_to_objects(geo, collection=None, max_inf=8):
    """Create one mesh object per geo 'obj' group.  Returns {name: object}."""
    collection = collection or bpy.context.scene.collection
    groups = {}
    for isl in geo.islands:
        groups.setdefault(isl.obj, []).append(isl)
    created = {}
    for oname, isls in groups.items():
        used = sorted({v for isl in isls for f in isl.faces for v in f})
        remap = {v: i for i, v in enumerate(used)}
        verts = [tuple(float(c) for c in geo.verts[v]) for v in used]
        faces, uvs, mats, mat_names = [], [], [], []
        for isl in isls:
            if isl.material not in mat_names:
                mat_names.append(isl.material)
            mi = mat_names.index(isl.material)
            for f, uv in zip(isl.faces, isl.uvs):
                faces.append([remap[v] for v in f])
                uvs.append(uv)
                mats.append(mi)
        me = bpy.data.meshes.new(oname)
        me.from_pydata(verts, [], faces)
        me.update()
        uvl = me.uv_layers.new(name="UVMap")
        flat = [c for uv in uvs for pair in uv for c in pair]
        uvl.data.foreach_set("uv", flat)
        for mname in mat_names:
            me.materials.append(get_material(mname))
        me.polygons.foreach_set("material_index", mats)
        me.polygons.foreach_set("use_smooth", [True] * len(faces))
        angles = [isl.sharp_angle for isl in isls if isl.sharp_angle]
        if angles:
            me.set_sharp_from_angle(angle=math.radians(min(angles)))
        ob = bpy.data.objects.new(oname, me)
        collection.objects.link(ob)
        # vertex groups
        bones = {}
        for v in used:
            w = normalize_weights(geo.weights[v], max_inf)
            for b, val in w.items():
                bones.setdefault(b, []).append((remap[v], val))
        for b, items in bones.items():
            vg = ob.vertex_groups.new(name=b)
            for idx, val in items:
                vg.add([idx], val, "REPLACE")
        created[oname] = ob
    return created


# ---------------------------------------------------------------------------
# preview rendering
# ---------------------------------------------------------------------------
def setup_preview(res=(600, 900), samples=24, bg=(0.32, 0.34, 0.37)):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 3
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "Standard"
    w = bpy.data.worlds.new("PreviewWorld")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (*bg, 1.0)
    w.node_tree.nodes["Background"].inputs[1].default_value = 1.0
    # key light
    sun = bpy.data.lights.new("Key", "SUN")
    sun.energy = 3.2
    sun.angle = math.radians(12)
    so = bpy.data.objects.new("Key", sun)
    so.rotation_euler = (math.radians(52), math.radians(8), math.radians(-38))
    sc.collection.objects.link(so)
    fill = bpy.data.lights.new("Fill", "SUN")
    fill.energy = 1.1
    fo = bpy.data.objects.new("Fill", fill)
    fo.rotation_euler = (math.radians(65), 0, math.radians(140))
    sc.collection.objects.link(fo)
    rim = bpy.data.lights.new("Rim", "SUN")
    rim.energy = 2.0
    ro = bpy.data.objects.new("Rim", rim)
    ro.rotation_euler = (math.radians(70), 0, math.radians(175))
    sc.collection.objects.link(ro)
    # ground
    bpy.ops.mesh.primitive_plane_add(size=30, location=(0, 0, 0))
    g = bpy.context.object
    g.name = "PreviewGround"
    gm = bpy.data.materials.new("PreviewGround")
    gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.2, 0.21, 0.23, 1)
    gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    g.data.materials.append(gm)
    cam = bpy.data.cameras.new("PreviewCam")
    cam.lens = 50
    cam.sensor_fit = "VERTICAL"
    cam.sensor_height = 36
    co = bpy.data.objects.new("PreviewCam", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    return co


def aim_camera(cam, loc, target):
    cam.location = Vector(loc)
    d = Vector(target) - Vector(loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def render_views(prefix, views, res=(600, 900)):
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = res
    paths = []
    for name, loc, target in views:
        aim_camera(sc.camera, loc, target)
        p = f"{prefix}_{name}.png"
        sc.render.filepath = p
        bpy.ops.render.render(write_still=True)
        paths.append(p)
    return paths
