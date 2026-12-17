"""Render inspection views of the generated geometry.

usage: blender -b --factory-startup -P preview.py -- <out_prefix> [parts]
       parts: comma list of generator modules to run (body,hand,head,outfit,all)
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

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out = argv[0] if argv else os.path.join(HERE, "..", "..", "_scratch", "preview")
parts = argv[1].split(",") if len(argv) > 1 else ["body"]
closeup = argv[2] if len(argv) > 2 else ""

t0 = time.time()
blend.reset_scene()
geo = Geo()
if "body" in parts or "all" in parts:
    import body
    body.build_body(geo)
if "hand" in parts or "all" in parts:
    import hands
    hands.build_hands(geo)
if "head" in parts or "all" in parts:
    import head
    head.build_head(geo)
if "outfit" in parts or "all" in parts:
    import outfit
    outfit.build_outfit(geo)
print("GEO_REPORT", geo.report(), "verts", len(geo.verts))
objs = blend.geo_to_objects(geo)
cam = blend.setup_preview()
if closeup == "hand":
    views = [
        ("dorsal", (1.05, -0.25, 1.30), (0.60, -0.02, 1.00)),
        ("palmar", (0.55, -0.55, 0.62), (0.60, -0.02, 1.00)),
        ("front", (0.62, -0.75, 1.02), (0.60, -0.02, 1.00)),
        ("thumb", (0.85, -0.55, 1.12), (0.56, -0.05, 1.01)),
    ]
    res = (600, 600)
elif closeup == "joints":
    views = [
        ("hip_f", (0.35, -1.25, 0.95), (0.03, 0.0, 0.88)),
        ("hip_b", (-0.45, 1.25, 1.0), (0.0, 0.0, 0.90)),
        ("shoulder_l", (0.85, -0.85, 1.75), (0.22, 0.0, 1.43)),
        ("knee", (0.75, -0.95, 0.60), (0.10, 0.0, 0.50)),
    ]
    res = (600, 600)
elif closeup:
    views = [
        ("face_front", (0.0, -0.75, 1.67), (0.0, 0.0, 1.66)),
        ("face_34", (0.45, -0.60, 1.68), (0.0, 0.0, 1.66)),
        ("face_side", (0.75, 0.0, 1.67), (0.0, 0.0, 1.66)),
        ("hand_l", (0.95, -0.45, 1.10), (0.60, 0.0, 1.00)),
    ]
    res = (600, 600)
else:
    views = [
        ("front", (0.0, -3.7, 1.05), (0.0, 0.0, 0.92)),
        ("q34", (2.3, -2.9, 1.35), (0.0, 0.0, 0.92)),
        ("side", (3.7, 0.0, 1.05), (0.0, 0.0, 0.92)),
        ("back", (-0.8, 3.6, 1.25), (0.0, 0.0, 0.92)),
    ]
    res = (600, 900)
paths = blend.render_views(out, views, res)
print("RENDERED", paths, "seconds", round(time.time() - t0, 1))
