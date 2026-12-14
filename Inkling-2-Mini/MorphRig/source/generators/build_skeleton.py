#!/usr/bin/env python3
"""Author the deformation skeleton for the MORPHRIG cyberpunk Operative.

Ground origin, Z-up. Character forward = -Y, character right = +X.
Standing height 1.80 m.

Usage:
  blender -b --factory-startup -P build_skeleton.py -- <output_blend>
"""
import bpy
import math
from mathutils import Vector, Matrix, Euler
from bpy_extras.io_utils import ImportHelper
import sys

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUTPUT = argv[0] if argv else "/tmp/skeleton.blend"


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    arm = bpy.data.armatures.new("OperativeSkeleton")
    arm_obj = bpy.data.objects.new("OperativeSkeleton", arm)
    bpy.context.scene.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj

    with bpy.context.temp_override(object=arm_obj, active_object=arm_obj, scene=bpy.context.scene):
        bpy.ops.object.mode_set(mode="EDIT")
        eb = arm.edit_bones

        def B(name, head, tail, parent=None, connect=False):
            b = eb.new(name)
            b.head = Vector(head)
            b.tail = Vector(tail)
            b.use_connect = connect
            if parent:
                pb = eb.get(parent)
                if pb is None:
                    raise RuntimeError("missing parent " + parent)
                b.parent = pb
            return b

        # root at ground origin, independent of pelvis
        B("root", (0, 0, 0.001), (0, 0, 0.05))
        # pelvis
        B("pelvis", (0, 0, 0.92), (0, 0, 1.00), parent="root")
        # spine chain
        B("spine_01", (0, 0, 0.98), (0, 0, 1.08), parent="pelvis")
        B("spine_02", (0, 0, 1.08), (0, 0, 1.22), parent="spine_01")
        B("chest", (0, 0, 1.22), (0, 0, 1.36), parent="spine_02")
        B("neck", (0, 0, 1.36), (0, 0, 1.47), parent="chest")
        B("head", (0, 0, 1.47), (0, 0, 1.60), parent="neck")

        # face bones (forward = -Y)
        B("eye_l", (-0.045, -0.05, 1.575), (-0.045, -0.16, 1.575), parent="head")
        B("eye_r", (0.045, -0.05, 1.575), (0.045, -0.16, 1.575), parent="head")
        B("brow_l", (-0.058, -0.055, 1.612), (-0.058, -0.10, 1.612), parent="head")
        B("brow_r", (0.058, -0.055, 1.612), (0.058, -0.10, 1.612), parent="head")
        B("jaw", (0.0, -0.02, 1.47), (0.0, -0.075, 1.425), parent="head")
        B("tongue", (0.0, -0.045, 1.455), (0.0, -0.095, 1.45), parent="jaw")

        # arms (left = -X, right = +X)
        for side, sgn in (("l", -1.0), ("r", 1.0)):
            B("clavicle_" + side, (0.065 * sgn, 0.0, 1.35), (0.18 * sgn, 0.0, 1.33), parent="chest")
            B("upper_arm_" + side, (0.18 * sgn, 0.0, 1.33), (0.225 * sgn, 0.0, 1.08), parent="clavicle_" + side)
            B("lower_arm_" + side, (0.225 * sgn, 0.0, 1.08), (0.245 * sgn, 0.0, 0.905), parent="upper_arm_" + side)
            B("hand_" + side, (0.245 * sgn, 0.0, 0.905), (0.245 * sgn, -0.115, 0.845), parent="lower_arm_" + side)
            B("twist_lower_arm_" + side, (0.225 * sgn, 0.0, 1.08), (0.225 * sgn, 0.0, 0.905), parent="clavicle_" + side)

            # fingers: fan along X axis (character-forward = -Y, right = +X)
            xs = [-0.030, -0.010, 0.012, 0.034]  # index..pinky fan (relative)
            for i in range(4):
                fx = 0.245 * sgn + (xs[i] * 0.55)
                src_parent = "hand_" + side
                B(f"finger_{i}_{side}_1", (fx, -0.115, 0.845), (fx, -0.185, 0.815), parent=src_parent)
                B(f"finger_{i}_{side}_2", (fx, -0.185, 0.815), (fx, -0.245, 0.790), parent=f"finger_{i}_{side}_1")
                B(f"finger_{i}_{side}_3", (fx, -0.245, 0.790), (fx, -0.290, 0.775), parent=f"finger_{i}_{side}_2")
            thumb_x = 0.245 * sgn + (0.012 * 0.0)
            # thumb: offset toward character's forward-side, roughly perpendicular fan
            tx = 0.245 * sgn + (-0.020 if side == "l" else 0.020)
            B("thumb_" + side + "_1", (tx, -0.10, 0.835), (tx, -0.155, 0.800), parent="hand_" + side)
            B("thumb_" + side + "_2", (tx, -0.155, 0.800), (tx, -0.205, 0.785), parent="thumb_" + side + "_1")
            B("thumb_" + side + "_3", (tx, -0.205, 0.785), (tx, -0.245, 0.780), parent="thumb_" + side + "_2")

        # legs
        for side, sgn in (("l", -1.0), ("r", 1.0)):
            B("thigh_" + side, (0.115 * sgn, 0.0, 0.92), (0.115 * sgn, 0.0, 0.50), parent="pelvis")
            B("shin_" + side, (0.115 * sgn, 0.0, 0.50), (0.115 * sgn, 0.0, 0.11), parent="thigh_" + side)
            B("foot_" + side, (0.115 * sgn, 0.0, 0.11), (0.115 * sgn, -0.115, 0.055), parent="shin_" + side)
            B("toe_" + side, (0.115 * sgn, -0.115, 0.055), (0.115 * sgn, -0.215, 0.028), parent="foot_" + side)
            B("twist_shin_" + side, (0.115 * sgn, 0.0, 0.50), (0.115 * sgn, 0.0, 0.11), parent="thigh_" + side)

        bpy.ops.object.mode_set(mode="OBJECT")

    bpy.ops.wm.save_as_mainfile(filepath=OUTPUT)
    print("saved", OUTPUT)


if __name__ == "__main__":
    build()
