#!/usr/bin/env python3
"""Assemble presentation/*.mp4 from the frames written by tools/render_showcase.py.

usage:
    python3 tools/make_videos.py [--frames DIR] [--out DIR] [--only turntable,motion,face] [--crf 18]

Frames are composited with Pillow (captions, clip metadata, word highlight for
the speech sample) and piped as raw RGB into ffmpeg (H.264, yuv420p, 30 fps).
The speech video is muxed with source/audio/dialogue.wav.
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FPS = 30


def font(size):
    return ImageFont.load_default(size=size)


def load_sidecar(frames, part):
    path = os.path.join(frames, part + ".json")
    if not os.path.exists(path):
        return {}
    with open(path) as fh:
        return json.load(fh)


def frame(frames, name):
    return Image.open(os.path.join(frames, name)).convert("RGB")


def content_rows(img):
    """First and last picture row that holds the figure.

    The studio backdrop is horizontally smooth (row standard deviation ~0.4)
    while a row crossing the figure has a large spread, so the row standard
    deviation is a cheap detector that needs no reference frame.
    """
    a = np.asarray(img.convert("L"), dtype=np.float32)
    sd = a.std(axis=1)
    soft = np.nonzero(sd > 3.0)[0]
    hard = np.nonzero(sd > 20.0)[0]
    head = int(soft[0]) if soft.size else a.shape[0]
    feet = int(hard[-1]) if hard.size else head
    return head, feet


def shift_up(img, px):
    """Move the picture up by px rows so the caption bar cannot hide the feet.

    The vacated strip takes the mean colour of the bottom rows; it always ends
    up behind the bar.
    """
    px = int(px)
    if px <= 0:
        return img
    a = np.asarray(img)
    h = a.shape[0]
    px = min(px, h - 1)
    fill = a[h - 4:].reshape(-1, a.shape[2]).mean(axis=0).astype(a.dtype)
    out = np.empty_like(a)
    out[:h - px] = a[px:]
    out[h - px:] = fill
    return Image.fromarray(out)


def plan_shift(paths, hh, h, margin=10):
    """Rows to move the picture up so nothing below a caption bar of hh px is hidden."""
    head, feet = h, 0
    for p in paths:
        hd, ft = content_rows(Image.open(p))
        head, feet = min(head, hd), max(feet, ft)
    need = feet - (h - hh) + margin
    return max(0, min(need, head - margin))


def bar(img, box, alpha=165, fill=(12, 14, 18)):
    """Darken a rectangle so text stays readable over the render."""
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(ov).rectangle(box, fill=fill + (alpha,))
    return Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")


def text(img, xy, s, size, fill=(255, 255, 255), anchor="la"):
    ImageDraw.Draw(img).text(xy, s, font=font(size), fill=fill, anchor=anchor)
    return img


def bar_height(h, sub=None, sub2=None):
    k = h / 720.0
    return int((58 + (26 if sub else 0) + (24 if sub2 else 0)) * k)


def caption(img, title, sub=None, sub2=None):
    w, h = img.size
    k = h / 720.0
    hh = bar_height(h, sub, sub2)
    img = bar(img, (0, h - hh, w, h), alpha=205)
    y = h - hh + int(8 * k)
    img = text(img, (int(18 * k), y), title, int(26 * k))
    y += int(34 * k)
    if sub:
        img = text(img, (int(18 * k), y), sub, int(18 * k), fill=(200, 214, 228))
        y += int(24 * k)
    if sub2:
        img = text(img, (int(18 * k), y), sub2, int(16 * k), fill=(160, 176, 192))
    return img


class Writer:
    def __init__(self, path, w, h, audio=None, crf=18, audio_dur=None):
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", "%dx%d" % (w, h), "-r", str(FPS), "-i", "-"]
        if audio:
            cmd += ["-i", audio, "-af", "apad=whole_dur=%.4f" % audio_dur,
                    "-c:a", "aac", "-b:a", "192k"]
        cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", str(crf), "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", path]
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        self.n = 0

    def write(self, img):
        self.p.stdin.write(img.convert("RGB").tobytes())
        self.n += 1

    def close(self):
        self.p.stdin.close()
        rc = self.p.wait()
        if rc != 0:
            raise SystemExit("ffmpeg failed with code %d" % rc)
        return self.n


def turntable(frames, out, crf):
    meta = load_sidecar(frames, "turntable")
    n = int(meta.get("frames", 0))
    if n == 0:
        print("turntable: no frames, skipped")
        return
    first = frame(frames, "turntable_0000.png")
    w, h = first.size
    wr = Writer(os.path.join(out, "turntable.mp4"), w, h, crf=crf)
    sub = ("LOD0: 26,640 tris, 5 materials, 102 exported bones. Rendered with Blender Cycles "
           "from the delivered asset (same mesh, textures and rig as export/).")
    shift = plan_shift([os.path.join(frames, "turntable_%04d.png" % f) for f in range(n)],
                       bar_height(h, sub, "x"), h)
    print("turntable: picture shifted up %d px to clear the caption bar" % shift)
    for loop in range(2):
        for f in range(n):
            img = shift_up(frame(frames, "turntable_%04d.png" % f), shift)
            img = caption(img, "MorphRig Operative - neutral full-body turntable (rest pose)",
                          sub,
                          "azimuth %3d deg   frame %d/%d" % (360.0 * f / n, f + 1, n))
            wr.write(img)
    print("turntable.mp4", wr.close(), "frames")


def clip_line(m):
    bits = [m.get("form", ""), "%.2fs" % m.get("duration_s", 0.0), "%d frames" % m.get("source_frames", 0)]
    if m.get("layer") and m.get("layer") != "full_body":
        bits.append("layer " + m["layer"])
    if m.get("root_motion") and m["root_motion"] != "in_place":
        bits.append("root motion")
    if m.get("nominal_speed_cm_s"):
        bits.append("%d cm/s" % round(m["nominal_speed_cm_s"]))
    return "  |  ".join(bits)


def motion(frames, out, crf):
    meta = load_sidecar(frames, "motion")
    grid = load_sidecar(frames, "grid")
    ids = [k for k in meta.keys() if isinstance(meta[k], dict)]
    if not ids:
        print("motion: no frames, skipped")
        return
    first = frame(frames, "motion_%s_0000.png" % ids[0])
    w, h = first.size
    wr = Writer(os.path.join(out, "motion_showcase.mp4"), w, h, crf=crf)

    # title card (2 s) over the first clip's first frame
    t_shift = plan_shift([os.path.join(frames, "motion_%s_%04d.png" % (ids[0], i))
                          for i in range(int(meta[ids[0]]["rendered"]))],
                         bar_height(h, "x", "x"), h)
    base = shift_up(frame(frames, "motion_%s_0000.png" % ids[0]), t_shift)
    for i in range(60):
        img = caption(base.copy(), "MorphRig Operative - motion and state overview",
                      "%d clips at 30 fps from the baked rig actions, followed by the complete "
                      "96-entry inventory as a grid." % len(ids),
                      "Rendered with Blender Cycles from the delivered LOD0 asset. "
                      "In-place clips are shown in place; dash clips show their 2 m root motion.")
        wr.write(img)

    for cid in ids:
        m = meta[cid]
        n = int(m["rendered"])
        src = int(m.get("source_frames", n))
        notes = []
        ev = ", ".join(m.get("events") or [])
        if ev:
            notes.append("events: " + ev)
        if n < src:
            notes.append("excerpt: first %d of %d frames" % (n, src))
        sub = clip_line(m)
        sub2 = "   ".join(notes)
        # Loops whose whole cycle was rendered repeat a whole number of times so
        # the cut back to frame 0 is seamless; excerpts and one-shots play once
        # (one-shots hold their final pose until the 1 s minimum).
        if m.get("loop") and n == src:
            total = max(1, int(round(45.0 / n))) * n
        else:
            total = max(n, 30)
        shift = plan_shift([os.path.join(frames, "motion_%s_%04d.png" % (cid, i)) for i in range(n)],
                           bar_height(h, sub, sub2), h)
        for i in range(total):
            fi = (i % n) if m.get("loop") else min(i, n - 1)
            img = shift_up(frame(frames, "motion_%s_%04d.png" % (cid, fi)), shift)
            img = caption(img, cid, sub, sub2)
            wr.write(img)

    # ---- the complete inventory as a 4 x 4 grid -------------------------------
    cells = [k for k in grid.keys() if isinstance(grid[k], dict)]
    if cells:
        cw, ch = frame(frames, "grid_%s_0000.png" % cells[0]).size
        cols, rows = 4, 4
        per = cols * rows
        foot = int(40 * h / 720.0)             # footer strip under the 4 x 4 block
        scale = min(1.0, (h - foot) / float(ch * rows))
        sw, sh = int(round(cw * scale)), int(round(ch * scale))
        ox, oy = (w - sw * cols) // 2, 0
        f_lab = font(int(round(13 * h / 720.0)))
        pages = (len(cells) + per - 1) // per
        for p in range(pages):
            page = cells[p * per:(p + 1) * per]
            nfr = max(int(grid[c]["rendered"]) for c in page)
            for rep in range(2):
                for f in range(nfr):
                    canvas = Image.new("RGB", (w, h), (10, 12, 16))
                    for k, cid in enumerate(page):
                        n = int(grid[cid]["rendered"])
                        img = frame(frames, "grid_%s_%04d.png" % (cid, min(f, n - 1)))
                        if scale != 1.0:
                            img = img.resize((sw, sh), Image.LANCZOS)
                        canvas.paste(img, (ox + (k % cols) * sw, oy + (k // cols) * sh))
                    for k, cid in enumerate(page):
                        x0, y0 = ox + (k % cols) * sw, oy + (k // cols) * sh
                        lw = int(f_lab.getlength(cid)) + 12
                        # label sits in the empty bottom-left corner of the cell
                        canvas = bar(canvas, (x0, y0 + sh - 20, x0 + lw, y0 + sh), alpha=175)
                        text(canvas, (x0 + 6, y0 + sh - 18), cid, int(round(13 * h / 720.0)))
                    canvas = bar(canvas, (0, h - foot, w, h), alpha=235)
                    text(canvas, (12, h - foot + int(8 * h / 720.0)),
                         "All required entries (%d/96) - each cell plays its clip time-compressed to %.1f s, "
                         "looped. Page %d/%d" % (len(cells), nfr / float(FPS), p + 1, pages),
                         int(round(17 * h / 720.0)))
                    wr.write(canvas)
    print("motion_showcase.mp4", wr.close(), "frames")


def face(frames, out, crf):
    meta = load_sidecar(frames, "face")
    m = meta.get("dialogue")
    if not m:
        print("face: no frames, skipped")
        return
    n = int(m["rendered"])
    first = frame(frames, "face_dialogue_0000.png")
    w, h = first.size
    with open(os.path.join(ROOT, "source", "audio", "dialogue_alignment.json")) as fh:
        al = json.load(fh)
    words = al["words"]
    # the alignment words carry no punctuation; show the transcript tokens instead
    tokens = al.get("text", "").split()
    if len(tokens) == len(words):
        words = [dict(w, display=t) for w, t in zip(words, tokens)]
    else:
        words = [dict(w, display=w["word"]) for w in words]
    marks = al.get("emotion_marks", [])
    dur = n / float(FPS)
    wr = Writer(os.path.join(out, "face_performance.mp4"), w, h,
                audio=os.path.join(ROOT, "source", "audio", "dialogue.wav"), crf=crf, audio_dur=dur)
    k = h / 720.0
    f_big, f_small = font(int(17 * k)), font(int(14 * k))
    # lay the transcript out once: list of (word, x, y, start, end)
    maxw = w - int(36 * k)
    lay, x, y = [], int(18 * k), 0
    for wd in words:
        tw = f_small.getlength(wd["display"] + " ")
        if x + tw > maxw:
            x, y = int(18 * k), y + int(20 * k)
        lay.append((wd, x, y))
        x += tw
    lines = y // int(20 * k) + 1
    for i in range(n):
        t = i / float(FPS)
        img = frame(frames, "face_dialogue_%04d.png" % i)
        hh = int((64 + 20 * lines) * k)
        img = bar(img, (0, h - hh, w, h))
        emo = next((mk["label"] for mk in marks if mk["start_s"] <= t < mk["end_s"]), "")
        text(img, (int(18 * k), h - hh + int(8 * k)),
             "dialogue  |  spoken performance  |  %.2f s  |  %d SpeechWord markers  |  emotion: %s"
             % (m.get("duration_s", dur), sum(1 for e in (m.get("events") or []) if e == "SpeechWord"), emo),
             int(17 * k))
        d = ImageDraw.Draw(img)
        for wd, wx, wy in lay:
            on = wd["start_s"] <= t < wd["end_s"]
            d.text((wx, h - hh + int(36 * k) + wy), wd["display"], font=f_small,
                   fill=(90, 230, 255) if on else (225, 228, 232))
        wr.write(img)
    print("face_performance.mp4", wr.close(), "frames")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", default=os.path.join(ROOT, "_scratch", "video"))
    ap.add_argument("--out", default=os.path.join(ROOT, "presentation"))
    ap.add_argument("--only", default="turntable,motion,face")
    ap.add_argument("--crf", type=int, default=18)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    only = a.only.split(",")
    if "turntable" in only:
        turntable(a.frames, a.out, a.crf)
    if "motion" in only:
        motion(a.frames, a.out, a.crf)
    if "face" in only:
        face(a.frames, a.out, a.crf)
    return 0


if __name__ == "__main__":
    sys.exit(main())
