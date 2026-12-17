"""UV overlap audit for the generated character (pure Python, no Blender).

usage: python3 tools/check_uv.py [--detail 1.0] [--res 512] [--raw] [--json out.json]

The asset contract allows mirrored islands (left/right parts that share one
atlas rectangle on purpose) and the two sides of one thin part sharing texels,
but not unrelated face areas stacked on the same texels.  The audit groups the
faces of every island into UV parts (meshlib.uv_parts) and reports

    cover      how many times the island rectangle is covered by its parts
    overlap    share of the island's covered texels that more than one part
               covers
    parts      every part with its face range and UV box

It fails when an island covers its rectangle more than 1.05 times or when more
than 2 % of its texels are shared by different parts.  --raw audits the
generators before meshlib.deoverlap() runs.
"""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, "..", "source", "generators")
sys.path.insert(0, GEN)

from meshlib import uv_parts  # noqa: E402

#: islands whose stacking is part of the published layout
ALLOWED = {
    "eyeball": "both eyeballs share the rectangle (polar map, right eye mirrored)",
}


def build(detail, raw=False):
    import character
    return character.build(detail, deoverlap=not raw)


def _raster(isl, faces, res):
    m = np.zeros((res, res), dtype=bool)
    for fi in faces:
        uv = isl.uvs[fi]
        for k in range(1, len(uv) - 1):
            ua, ub, uc = uv[0], uv[k], uv[k + 1]
            ax, ay = ua[0] * res, (1.0 - ua[1]) * res
            bx, by = ub[0] * res, (1.0 - ub[1]) * res
            cx, cy = uc[0] * res, (1.0 - uc[1]) * res
            x0 = max(int(math.floor(min(ax, bx, cx))), 0)
            x1 = min(int(math.ceil(max(ax, bx, cx))), res - 1)
            y0 = max(int(math.floor(min(ay, by, cy))), 0)
            y1 = min(int(math.ceil(max(ay, by, cy))), res - 1)
            den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if x1 < x0 or y1 < y0 or abs(den) < 1e-12:
                continue
            X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
            w0 = ((by - cy) * (X - cx) + (cx - bx) * (Y - cy)) / den
            w1 = ((cy - ay) * (X - cx) + (ax - cx) * (Y - cy)) / den
            w2 = 1.0 - w0 - w1
            m[y0:y1 + 1, x0:x1 + 1] |= (w0 > 1e-3) & (w1 > 1e-3) & (w2 > 1e-3)
    return m


def island_report(isl, res):
    u0, v0, u1, v1 = isl.uv_rect
    rect_area = (u1 - u0) * (v1 - v0)
    parts = uv_parts(isl)
    cnt = np.zeros((res, res), dtype=np.int16)
    rows = []
    for part in parts:
        faces = [f for l in part["layers"] for f in l["faces"]]
        cnt += _raster(isl, faces, res)
        rows.append(dict(first=min(faces), last=max(faces), faces=len(faces),
                         sides=len(part["layers"]), area=round(part["area"] / rect_area, 3),
                         box=[round(x, 3) for x in part["box"]]))
    cov = int((cnt > 0).sum())
    over = int((cnt > 1).sum())
    return dict(name=isl.name, material=isl.material, faces=len(isl.faces),
                rect=[round(x, 4) for x in isl.uv_rect],
                cover_ratio=round(sum(p["area"] for p in parts) / rect_area, 3) if rect_area else 0.0,
                overlap=round(over / max(cov, 1), 4), parts=rows)


def main():
    argv = sys.argv[1:]
    detail = float(argv[argv.index("--detail") + 1]) if "--detail" in argv else 1.0
    res = int(argv[argv.index("--res") + 1]) if "--res" in argv else 512
    out = argv[argv.index("--json") + 1] if "--json" in argv else None
    raw = "--raw" in argv
    geo = build(detail, raw)
    rep = {"schema": "morphrig.uv/1", "detail": detail, "raw": raw, "islands": []}
    bad = 0
    by_rect = {}
    for isl in geo.islands:
        r = island_report(isl, res)
        r["allowed"] = isl.name in ALLOWED
        rep["islands"].append(r)
        by_rect.setdefault((r["material"], tuple(r["rect"])), []).append(r["name"])
        if (not r["allowed"]) and (r["cover_ratio"] > 1.05 or r["overlap"] > 0.02):
            bad += 1
            print("%-6s %-18s faces %4d  cover x%.2f  overlap %3.0f%%  parts %d"
                  % (r["material"], r["name"], r["faces"], r["cover_ratio"], r["overlap"] * 100,
                     len(r["parts"])))
            for part in r["parts"][:10]:
                print("        faces %4d-%-4d (%4d, %d side%s) area x%.2f box %s"
                      % (part["first"], part["last"], part["faces"], part["sides"],
                         "" if part["sides"] == 1 else "s", part["area"], part["box"]))
    for (mat, rect), names in sorted(by_rect.items()):
        if len(names) > 1:
            print("shared rect %s %s: %s" % (mat, rect, ", ".join(names)))
    rep["problems"] = bad
    print("UV", "OK" if bad == 0 else "PROBLEMS (%d islands)" % bad)
    if out:
        with open(out, "w") as fh:
            json.dump(rep, fh, indent=1)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
