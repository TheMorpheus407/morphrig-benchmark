"""Render inspection views of the generated head and left hand, posed with
real bone transforms taken from armature_util.

usage: blender -b --factory-startup -P preview_head.py -- <out_prefix> [detail]

The pose table below documents the armature-space axis and angle of every
bone rotation, so the production rig can reuse exactly the same numbers.
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy  # noqa: E402
import numpy as np  # noqa: E402
import blend  # noqa: E402
from meshlib import Geo  # noqa: E402
import armature_util as AU  # noqa: E402
import skeleton_def as S  # noqa: E402
import uvatlas as A  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out = argv[0] if argv else os.path.join(HERE, "..", "..", "_scratch", "head2")
detail = float(argv[1]) if len(argv) > 1 else 1.0

X = (1.0, 0.0, 0.0)
Y = (0.0, 1.0, 0.0)
Z = (0.0, 0.0, 1.0)

# name -> list of (bone, armature-space axis, degrees)
POSES = {
    "rest": [],
    "jaw_open": [("jaw", X, 20.0)],
    "lips_press": [("lip_upper", X, 6.0), ("lip_lower", X, -4.0)],
    "smile": [("lip_corner_l", Y, -14.0), ("lip_corner_r", Y, 14.0),
              ("cheek_l", X, -9.0), ("cheek_r", X, -9.0)],
    "frown": [("lip_corner_l", Y, 11.0), ("lip_corner_r", Y, -11.0),
              ("brow_inner_l", Y, 6.0), ("brow_inner_r", Y, -6.0)],
    "pucker": [("lip_corner_l", Z, -11.0), ("lip_corner_r", Z, 11.0),
               ("lip_upper", X, -5.0), ("lip_lower", X, 5.0)],
    "funnel": [("lip_corner_l", Z, -15.0), ("lip_corner_r", Z, 15.0),
               ("jaw", X, 9.0), ("lip_upper", X, -4.0), ("lip_lower", X, 4.0)],
    "brow_raise": [("brow_inner_l", Y, -9.0), ("brow_inner_r", Y, 9.0),
                   ("brow_outer_l", Y, 9.0), ("brow_outer_r", Y, -9.0),
                   ("brow_mid_l", X, -6.0), ("brow_mid_r", X, -6.0)],
    "brow_furrow": [("brow_inner_l", Y, 8.0), ("brow_inner_r", Y, -8.0),
                    ("brow_mid_l", X, 6.0), ("brow_mid_r", X, 6.0),
                    ("brow_outer_l", X, 4.0), ("brow_outer_r", X, 4.0)],
    "blink": [("eyelid_upper_l", X, 39.5), ("eyelid_upper_r", X, 39.5),
              ("eyelid_lower_l", X, -2.0), ("eyelid_lower_r", X, -2.0)],
    "wink": [("eyelid_upper_l", X, 39.5), ("eyelid_lower_l", X, -2.0),
             ("brow_inner_r", Y, -6.0)],
    "squint": [("eyelid_lower_l", X, -7.0), ("eyelid_lower_r", X, -7.0),
               ("cheek_l", X, -7.0), ("cheek_r", X, -7.0)],
    "cheek_raise": [("cheek_l", X, -10.0), ("cheek_r", X, -10.0)],
    "eyes_left": [("eye_l", Z, 15.0), ("eye_r", Z, 15.0),
                  ("eyelid_upper_l", Z, 12.0), ("eyelid_upper_r", Z, 12.0),
                  ("eyelid_lower_l", Z, 10.0), ("eyelid_lower_r", Z, 10.0)],
    "eyes_up": [("eye_l", X, -15.0), ("eye_r", X, -15.0),
                ("eyelid_upper_l", X, -12.0), ("eyelid_upper_r", X, -12.0),
                ("eyelid_lower_l", X, -9.0), ("eyelid_lower_r", X, -9.0)],
    "tongue_up": [("jaw", X, 14.0), ("tongue_03", X, -30.0)],
    "tongue_out": [("jaw", X, 12.0), ("tongue_03", X, -18.0)],
}

FACE_VIEWS = {
    "front": ((0.0, -0.82, 1.700), (0.0, -0.02, 1.672)),
    "q34": ((0.60, -0.66, 1.706), (0.0, -0.02, 1.672)),
    "side": ((0.86, -0.03, 1.680), (0.0, -0.03, 1.680)),
    "top": ((0.047, -0.385, 2.138), (0.0, -0.04, 1.690)),   # 53 deg above
}
HAND_VIEW = ("hand_l", ((1.02, -0.46, 1.18), (0.60, -0.01, 1.00)))


def pose_world(arm, bone, axis, deg):
    """Rotate a pose bone about an armature-space axis through its head.

    armature_util.pose_world_rot() converts the axis into the bone rest
    frame and then converts the whole rotation back into the armature frame,
    which conjugates it twice for bones whose rest frame is not the
    identity.  The axis is therefore pre-multiplied with the bone rest
    rotation here so that the resulting armature-space rotation is exactly
    the one asked for.  (armature_util.pose_world_rot would need the same
    fix upstream; it is not owned by this task.)
    """
    import numpy as _np
    rest = _np.array(arm.pose.bones[bone].bone.matrix_local.to_3x3(), dtype=float)
    a = rest.dot(_np.array(axis, dtype=float))
    AU.pose_world_rot(arm, bone, tuple(a), deg)


def add_iris_preview(objs, head_mod):
    """Give the eyeball a preview-only iris shader.

    The production look comes from the texture that is painted into the
    atlas; for the inspection renders the iris and the pupil are drawn from
    the very UV constants that head.EYE_UV publishes, so the polar layout
    can be judged in the images.  The shader is throw-away preview code and
    is not part of the asset.
    """
    import bpy
    ob = objs.get("Eyes")
    if ob is None:
        return
    u0, v0, u1, v1 = A.rect("Eyes", "eyeball")
    ev = head_mod.EYE_UV
    icu, icv = ev["iris_center_uv"]
    ir = ev["iris_radius_uv"]
    pr = ev["pupil_radius_uv"]
    mat = bpy.data.materials.new("EyesPreviewIris")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Roughness"].default_value = 0.30
    coord = nt.nodes.new("ShaderNodeTexCoord")
    sub = nt.nodes.new("ShaderNodeVectorMath")
    sub.operation = "SUBTRACT"
    sub.inputs[1].default_value = (u0, v0, 0.0)
    div = nt.nodes.new("ShaderNodeVectorMath")
    div.operation = "DIVIDE"
    div.inputs[1].default_value = (u1 - u0, v1 - v0, 1.0)
    ctr = nt.nodes.new("ShaderNodeVectorMath")
    ctr.operation = "SUBTRACT"
    ctr.inputs[1].default_value = (icu, icv, 0.0)
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position = 0.0
    els[0].color = (0.02, 0.02, 0.025, 1.0)
    els[1].position = pr * 0.96
    els[1].color = (0.02, 0.02, 0.025, 1.0)
    for pos, col in ((pr * 1.04, (0.26, 0.14, 0.07, 1.0)),
                     (ir * 0.90, (0.34, 0.20, 0.10, 1.0)),
                     (ir * 0.99, (0.11, 0.06, 0.035, 1.0)),
                     (ir * 1.03, (0.80, 0.79, 0.77, 1.0))):
        e = els.new(pos)
        e.color = col
    link = nt.links.new
    link(coord.outputs["UV"], sub.inputs[0])
    link(sub.outputs["Vector"], div.inputs[0])
    link(div.outputs["Vector"], ctr.inputs[0])
    link(ctr.outputs["Vector"], ln.inputs[0])
    link(ln.outputs["Value"], ramp.inputs["Fac"])
    link(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    ob.data.materials.append(mat)
    mi = len(ob.data.materials) - 1
    uvl = ob.data.uv_layers.active
    for poly in ob.data.polygons:
        uv = uvl.data[poly.loop_start].uv
        if u0 - 1e-4 <= uv[0] <= u1 + 1e-4 and v0 - 1e-4 <= uv[1] <= v1 + 1e-4:
            poly.material_index = mi


def main():
    t0 = time.time()
    blend.reset_scene()
    geo = Geo()
    import head
    import hands
    head.build_head(geo, detail)
    hands.build_hands(geo, detail)
    print("GEO_REPORT", geo.report(), "verts", len(geo.verts))
    objs = blend.geo_to_objects(geo)
    add_iris_preview(objs, head)
    arm = AU.build_armature("HeadTestRig")
    for ob in objs.values():
        AU.bind(ob, arm)
    cam = blend.setup_preview(res=(600, 600), samples=24)
    cam.data.lens = 85.0
    sc = bpy.context.scene
    sc.render.resolution_x, sc.render.resolution_y = 600, 600

    def shoot(prefix, view):
        loc, tgt = view
        blend.aim_camera(sc.camera, loc, tgt)
        sc.render.filepath = prefix
        bpy.ops.render.render(write_still=True)

    # rest, all views
    for name, view in FACE_VIEWS.items():
        shoot("%s_rest_%s.png" % (out, name), view)
    shoot("%s_rest_%s.png" % (out, HAND_VIEW[0]), HAND_VIEW[1])

    for name, moves in POSES.items():
        if name == "rest":
            continue
        AU.reset_pose(arm)
        for (bone, axis, deg) in moves:
            pose_world(arm, bone, axis, deg)
        for view in ("front", "q34"):
            shoot("%s_%s_%s.png" % (out, name, view), FACE_VIEWS[view])
    AU.reset_pose(arm)
    print("RENDERED", out, "seconds", round(time.time() - t0, 1))


main()
