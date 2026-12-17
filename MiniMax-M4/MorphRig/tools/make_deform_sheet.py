#!/usr/bin/env python3
"""Assemble docs/deformation_tests.png from the stills of tools/render_deform_tests.py.

usage:
    python3 tools/make_deform_sheet.py [--frames DIR] [--out FILE] [--cell WxH]
"""
import argparse
import json
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default=os.path.join(ROOT, "_scratch", "deform"))
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "deformation_tests.png"))
    ap.add_argument("--cell", default="300x375")
    a = ap.parse_args()
    with open(os.path.join(a.frames, "deform.json")) as fh:
        meta = json.load(fh)
    cw, ch = (int(c) for c in a.cell.lower().split("x"))
    views = meta["views"]
    poses = list(meta["poses"].keys())
    left, top, title_h = 70, 34, 44
    W = left + cw * len(poses)
    H = top + title_h + ch * len(views) + 26
    sheet = Image.new("RGB", (W, H), (14, 16, 20))
    d = ImageDraw.Draw(sheet)
    f_title = ImageFont.load_default(size=20)
    f_lab = ImageFont.load_default(size=14)
    d.text((left, 8), "MorphRig Operative - deformation test poses (LOD0, Cycles, control rig)",
           font=f_title, fill=(235, 238, 242))
    for i, tid in enumerate(poses):
        p = meta["poses"][tid]
        x = left + i * cw
        d.text((x + 6, top + 6), p["label"], font=f_lab, fill=(120, 225, 255))
        d.text((x + 6, top + 22), "%.2f m tall, IK clamps: %s"
               % (p["height_m"], "none" if not p["clamps"] else p["clamps"]),
               font=ImageFont.load_default(size=11), fill=(170, 182, 196))
    for j, v in enumerate(views):
        y = top + title_h + j * ch
        d.text((8, y + ch // 2 - 8), v, font=f_lab, fill=(200, 208, 220))
        for i, tid in enumerate(poses):
            im = Image.open(os.path.join(a.frames, "%s_%s.png" % (tid, v))).convert("RGB")
            sheet.paste(im.resize((cw, ch), Image.LANCZOS), (left + i * cw, y))
    d.text((left, H - 20), "Poses: source/generators/deform_tests.py; rendered by tools/render_deform_tests.py.",
           font=ImageFont.load_default(size=12), fill=(150, 162, 176))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    sheet.save(a.out)
    print("wrote", a.out, sheet.size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
