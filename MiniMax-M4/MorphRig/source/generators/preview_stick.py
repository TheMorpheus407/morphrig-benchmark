"""Fast stick-figure contact sheets for clip authoring (pure Python + PIL).

usage: python3 preview_stick.py <clip_id> [out.png] [frames=12] [views=front,side] [cols=6]
       python3 preview_stick.py --all <out_dir> [frames=8]
"""
import math
import os
import sys

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import clipdef  # noqa: E402
import pose as PS  # noqa: E402

LEFT = (70, 200, 255)
RIGHT = (255, 150, 60)
MID = (235, 235, 235)
DIM = (120, 125, 135)


def _color(name):
    if name.endswith("_l") or "_l_" in name:
        return LEFT
    if name.endswith("_r") or "_r_" in name:
        return RIGHT
    if name.startswith(("hair", "cable", "prop", "blade")):
        return DIM
    return MID


def draw_pose(d, sol, ox, oy, scale, view, label=""):
    """Draw one solved pose in a cell whose ground centre is (ox, oy)."""
    segs = PS.bone_segments(sol)
    if view == "front":
        px = lambda p: (ox + p[0] * scale, oy - p[2] * scale)
    elif view == "side":
        px = lambda p: (ox + p[1] * scale, oy - p[2] * scale)
    else:  # top (character's forward is up)
        px = lambda p: (ox + p[0] * scale, oy + p[1] * scale)
    d.line([(ox - 0.9 * scale, oy), (ox + 0.9 * scale, oy)], fill=(90, 95, 105), width=1)
    order = sorted(segs, key=lambda s: 0 if s[0] in ("root", "pelvis") else 1)
    for name, a, b in order:
        if name.startswith("socket") or name in ("root",):
            continue
        w = 3 if name in ("pelvis", "spine_03", "head", "thigh_l", "thigh_r", "upperarm_l", "upperarm_r") else 2
        d.line([px(a), px(b)], fill=_color(name), width=w)
    for name in ("head", "hand_l", "hand_r", "foot_l", "foot_r", "ball_l", "ball_r", "lowerarm_l", "lowerarm_r", "calf_l", "calf_r"):
        x, y = px(sol.P[name])
        d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(255, 255, 255))
    hx, hy = px(sol.P["head"])
    d.ellipse([hx - 9, hy - 16, hx + 9, hy + 2], outline=MID, width=2)
    if label:
        d.text((ox - 0.9 * scale + 4, oy + 4), label, fill=(200, 205, 215))


def sheet(clip, out, frames=None, views=("front", "side"), cols=6, scale=170, cell=(300, 330)):
    n = clip.frames if frames is None else int(frames)
    if n <= 1:
        idx = [0]
    else:
        idx = [int(round(i * clip.frames / (n - 1))) for i in range(n)]
    cw, ch = cell
    rows = (len(idx) + cols - 1) // cols
    img = Image.new("RGB", (cols * cw, rows * ch * len(views)), (24, 26, 30))
    d = ImageDraw.Draw(img)
    for r, f in enumerate(idx):
        t = f / clipdef.FPS
        sol = PS.solve(clip.at(t))
        for vi, view in enumerate(views):
            ox = (r % cols) * cw + cw // 2
            oy = vi * rows * ch + (r // cols) * ch + ch - 30
            ev = [e["name"] for e in clip.events if abs(e["t"] - t) <= 0.5 / clipdef.FPS + 1e-6]
            draw_pose(d, sol, ox, oy, scale, view, f"f{f} t={t:.2f} " + (",".join(ev) if ev else ""))
    img.save(out)
    return out


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return
    clipdef.load_all()
    if args[0] == "--all":
        outdir = args[1]
        n = int(args[2]) if len(args) > 2 else 8
        os.makedirs(outdir, exist_ok=True)
        for cid, c in clipdef.CLIPS.items():
            sheet(c, os.path.join(outdir, cid + ".png"), frames=n, cols=min(n, 8))
        print("wrote", len(clipdef.CLIPS), "sheets to", outdir)
        return
    cid = args[0]
    out = args[1] if len(args) > 1 else os.path.join(HERE, "..", "..", "_scratch", f"stick_{cid}.png")
    n = int(args[2]) if len(args) > 2 else 12
    views = tuple(args[3].split(",")) if len(args) > 3 else ("front", "side")
    cols = int(args[4]) if len(args) > 4 else 6
    c = clipdef.CLIPS[cid]
    print(sheet(c, out, frames=n, views=views, cols=cols), "frames", c.frames, "dur", c.dur)


if __name__ == "__main__":
    main()
