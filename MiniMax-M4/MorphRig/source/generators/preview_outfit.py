"""Render inspection views of the generated outfit.

usage: blender -b --factory-startup -P preview_outfit.py -- <out_prefix>
       builds body + hands + head + outfit and renders Cycles CPU views.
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
out = argv[0] if argv else os.path.join(HERE, "..", "..", "_scratch", "outfit")
setname = argv[1] if len(argv) > 1 else "all"

BODY_VIEWS = [
    ("body_front", (0.0, -3.70, 1.05), (0.0, 0.0, 0.92)),
    ("body_q34", (2.30, -2.90, 1.35), (0.0, 0.0, 0.92)),
    ("body_side", (3.70, 0.0, 1.05), (0.0, 0.0, 0.92)),
    ("body_back", (-0.80, 3.60, 1.25), (0.0, 0.0, 0.92)),
]

CLOSE_VIEWS = [
    ("chest", (0.00, -0.80, 1.38), (0.00, -0.06, 1.31)),
    ("chest_side", (0.75, -0.65, 1.40), (0.02, -0.05, 1.30)),
    ("back_unit", (-0.35, 1.15, 1.36), (-0.05, 0.12, 1.27)),
    ("back_cable", (-0.30, 1.05, 1.20), (-0.05, 0.13, 1.19)),
    ("cyber_q34", (-1.25, -0.85, 1.30), (-0.45, 0.00, 1.10)),
    ("cyber_side", (-1.55, 0.10, 1.20), (-0.45, 0.00, 1.10)),
    ("cyber_back", (-0.85, 1.00, 1.25), (-0.45, 0.02, 1.10)),
    ("cyber_hand", (-0.95, -0.55, 1.02), (-0.52, -0.01, 0.99)),
    ("hip_dock", (0.72, -0.75, 1.02), (0.17, 0.02, 0.98)),
    ("hip_dock_side", (1.05, -0.25, 1.00), (0.16, 0.02, 0.98)),
    ("knees_boots", (0.60, -1.05, 0.42), (0.10, 0.00, 0.42)),
    ("knees_side", (1.05, -0.15, 0.40), (0.10, 0.00, 0.40)),
    ("pauldron", (0.85, -0.75, 1.62), (0.22, 0.00, 1.44)),
    ("cell_slot", (-1.05, -0.35, 1.35), (-0.48, 0.00, 1.17)),
    ("cell_top", (-0.72, -0.18, 1.42), (-0.48, 0.00, 1.17)),
    ("beacon_front", (0.45, -0.62, 1.02), (0.18, 0.02, 0.99)),
    ("shoulder_back", (-0.55, 1.10, 1.60), (0.10, 0.05, 1.45)),
]

t0 = time.time()
blend.reset_scene()
geo = Geo()
import body  # noqa: E402
import hands  # noqa: E402
import head  # noqa: E402
import outfit  # noqa: E402
body.build_body(geo)
hands.build_hands(geo)
head.build_head(geo)
outfit.build_outfit(geo)
print("GEO_REPORT", geo.report(), "verts", len(geo.verts))
objs = blend.geo_to_objects(geo)
print("OBJECTS", sorted(objs.keys()))
cam = blend.setup_preview()

views = []
if setname in ("all", "body"):
    views += BODY_VIEWS
if setname in ("all", "close"):
    views += CLOSE_VIEWS
res = (600, 900)
paths = blend.render_views(out, views, res)
print("RENDERED", paths, "seconds", round(time.time() - t0, 1))
