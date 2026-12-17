"""Render the deformation test poses of SPEC.md section 6 (Blender Cycles).

The poses come from source/generators/deform_tests.py; each one is baked as a
single-frame action on the control rig (the same Baker the export uses) and
rendered from three views.  tools/make_deform_sheet.py turns the stills into
docs/deformation_tests.png.

usage:
    blender -b --factory-startup -P tools/render_deform_tests.py -- [options]

options:
    --out DIR       output directory (default _scratch/deform)
    --res WxH       resolution (default 640x800)
    --samples N     Cycles samples (default 48)
    --device gpu|cpu  default gpu
    --views a,b     views per pose (default front,q34,side)
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "source", "generators"))
sys.path.insert(0, HERE)

import bpy  # noqa: E402

import armature_util  # noqa: E402
import bake  # noqa: E402
import character  # noqa: E402
import clipdef  # noqa: E402
import deform_tests as DT  # noqa: E402
import export_and_bake as EB  # noqa: E402
import render_views as RV  # noqa: E402
import rig  # noqa: E402

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


def arg(name, default=None):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


def main():
    out = arg("--out", os.path.join(ROOT, "_scratch", "deform"))
    res = tuple(int(c) for c in arg("--res", "640x800").lower().split("x"))
    samples = int(arg("--samples", "48"))
    device = arg("--device", "gpu")
    views = (arg("--views") or "front,q34,side").split(",")
    os.makedirs(out, exist_ok=True)

    sc = RV.setup_scene(samples, res, device, "Standard")
    col = bpy.data.collections.new("Operative")
    sc.collection.children.link(col)
    materials = {name: EB.make_material(name) for name in EB.MAT_ORDER}
    geo = character.build(1.0)
    meshes = []
    ob, rep = EB.build_mesh(geo, "LOD0_Operative", EB.CHAR_GROUPS, col, materials)
    meshes.append(ob)
    for group in EB.PROPS:
        pob, _ = EB.build_mesh(geo, group, (group,), col, materials)
        meshes.append(pob)
    rig_ob = rig.build_rig("OperativeRig", shapes=True)
    exp_ob = armature_util.build_armature("Operative")
    for m in meshes:
        armature_util.bind(m, rig_ob)
    baker = bake.Baker(rig_ob, exp_ob)
    cam = RV.setup_studio(sc, col)
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("WGT_"):
            o.hide_render = True

    meta = {"res": list(res), "samples": samples, "views": views, "poses": {}}
    for tid, label, _fn in DT.TESTS:
        clip = clipdef.Clip("deform_" + tid, 1.0 / 30.0, form="pose",
                            notes="deformation test: " + label)
        clip.key(0.0, DT.build(tid))
        info = baker.bake_clip(clip)
        bake.assign_action(rig_ob, bpy.data.actions[info["action"]])
        sc.frame_set(info["frames"][0])
        rep_d = DT.report(tid)
        zs = [rep_d[k][2] for k in ("head", "hand_l", "hand_r", "foot_l", "foot_r", "ball_l", "ball_r")]
        zmin, zmax = min(zs), max(zs) + 0.18          # the head joint sits below the crown
        height = zmax - zmin
        dist = max(0.30, min(0.62, (height + 0.40) / 4.46))
        target = (0.0, 0.0, 0.5 * (zmin + zmax))
        meta["poses"][tid] = dict(label=label, action=info["action"], clamps=rep_d["clamps"],
                                  height_m=round(height, 3), dist_scale=round(dist, 3))
        for v in views:
            RV.aim_camera(cam, v, target_override=target, dist_scale=dist)
            sc.render.filepath = os.path.join(out, "%s_%s.png" % (tid, v))
            bpy.ops.render.render(write_still=True)
        print("[deform] %-22s %-26s clamps %s" % (tid, label, rep_d["clamps"]))
        sys.stdout.flush()
    with open(os.path.join(out, "deform.json"), "w") as fh:
        json.dump(meta, fh, indent=1)
    print("[deform] done %d poses x %d views" % (len(DT.TESTS), len(views)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
