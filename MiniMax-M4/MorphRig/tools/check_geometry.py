"""Validate the generated character geometry at every LOD (pure Python, no Blender).

usage: python3 tools/check_geometry.py [--json out.json]

Builds body + hands + head + outfit at detail 1.0 / 0.5 / 0.25 and checks the
asset-contract limits: triangle budgets, bone names, <= 8 influences per vertex,
no unweighted vertices, UVs inside their atlas rectangle, material slots.
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, "..", "source", "generators")
sys.path.insert(0, GEN)

import skeleton_def as S  # noqa: E402
import uvatlas as A  # noqa: E402
from meshlib import Geo, normalize_weights  # noqa: E402

LODS = [(1.0, 80000), (0.5, 40000), (0.25, 20000)]
BONES = set(S.BONE_BY_NAME)


def build(detail):
    import character
    return character.build(detail)


def check(detail, budget):
    geo = build(detail)
    issues = []
    total = 0
    by_obj = {}
    by_mat = {}
    for isl in geo.islands:
        t = isl.tri_count()
        total += t
        by_obj[isl.obj] = by_obj.get(isl.obj, 0) + t
        by_mat[isl.material] = by_mat.get(isl.material, 0) + t
        rect = A.ATLAS.get(isl.material, {}).get(isl.uv_rect_name) if hasattr(isl, "uv_rect_name") else None
        if rect is None:
            u0, v0, u1, v1 = isl.uv_rect
            for uv in isl.uvs:
                for (u, v) in uv:
                    if not (u0 - 1e-6 <= u <= u1 + 1e-6 and v0 - 1e-6 <= v <= v1 + 1e-6):
                        issues.append(f"{isl.name}: UV ({u:.3f},{v:.3f}) outside its rect")
                        break
                else:
                    continue
                break
        for f in isl.faces:
            if len(set(f)) != len(f):
                issues.append(f"{isl.name}: degenerate face {f}")
    used = sorted({v for isl in geo.islands for f in isl.faces for v in f})
    for v in used:
        w = normalize_weights(geo.weights[v], 8)
        if not w:
            issues.append(f"vertex {v} has no bone weights")
            continue
        if len(w) > 8:
            issues.append(f"vertex {v} has {len(w)} influences")
        for b in w:
            if b not in BONES:
                issues.append(f"vertex {v} weighted to unknown bone {b}")
    mats = sorted(by_mat)
    if len(mats) > 8:
        issues.append(f"{len(mats)} material slots (> 8): {mats}")
    if total > budget:
        issues.append(f"{total} triangles exceeds the LOD budget {budget}")

    # measured world-space bounds (rest pose, metres, Z up) per object and overall
    lo = np.full(3, 1e9)
    hi = np.full(3, -1e9)
    obj_bounds = {}
    for isl in geo.islands:
        idx = sorted({v for f in isl.faces for v in f})
        if not idx:
            continue
        co = np.array([geo.verts[v] for v in idx])
        mn, mx = co.min(0), co.max(0)
        lo = np.minimum(lo, mn)
        hi = np.maximum(hi, mx)
        b = obj_bounds.setdefault(isl.obj, [mn.copy(), mx.copy()])
        b[0] = np.minimum(b[0], mn)
        b[1] = np.maximum(b[1], mx)
    height = float(hi[2] - lo[2])
    if abs(height - 1.80) > 0.05:
        issues.append(f"measured height {height:.4f} m is not 1.80 m (+-0.05)")

    return dict(detail=detail, triangles=total, budget=budget, objects=by_obj, materials=by_mat,
                vertices=len(used), islands=len(geo.islands),
                bounds=dict(min=[round(float(x), 4) for x in lo], max=[round(float(x), 4) for x in hi],
                            height_m=round(height, 4)),
                object_bounds={k: dict(min=[round(float(x), 4) for x in v[0]],
                                       max=[round(float(x), 4) for x in v[1]])
                               for k, v in sorted(obj_bounds.items())},
                issues=sorted(set(issues))[:20],
                n_issues=len(set(issues)))


def main():
    out = None
    if "--json" in sys.argv:
        out = sys.argv[sys.argv.index("--json") + 1]
    rep = {"schema": "morphrig.geometry/1", "lods": []}
    ok = True
    for detail, budget in LODS:
        r = check(detail, budget)
        rep["lods"].append(r)
        ok = ok and not r["issues"]
        print(f"LOD detail {detail:<4} tris {r['triangles']:>6} / {budget:<6} verts {r['vertices']:>6} "
              f"islands {r['islands']:>3} mats {sorted(r['materials'])}")
        print("    objects:", {k: v for k, v in sorted(r["objects"].items())})
        print("    bounds: min %s max %s height %.4f m" % (r["bounds"]["min"], r["bounds"]["max"],
                                                         r["bounds"]["height_m"]))
        print("    top z per object:", {k: v["max"][2] for k, v in r["object_bounds"].items()})
        for i in r["issues"]:
            print("    ISSUE", i)
        if r["n_issues"] > len(r["issues"]):
            print(f"    ... {r['n_issues'] - len(r['issues'])} more")
    print("GEOMETRY", "OK" if ok else "PROBLEMS")
    if out:
        with open(out, "w") as f:
            json.dump(rep, f, indent=1)
        print("wrote", out)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
