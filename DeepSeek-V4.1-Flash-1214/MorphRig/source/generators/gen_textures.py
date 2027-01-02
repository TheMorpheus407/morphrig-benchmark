#!/usr/bin/env python3
"""Procedural texture generator for the MORPHRIG Operative.
All textures are authored procedurally with numpy/PIL (no external texture downloads).
Run: python3 gen_textures.py <output_dir>
"""
import os, sys, math
import numpy as np
from PIL import Image

S = 1024

def rng(seed):
    return np.random.default_rng(seed)

def value_noise(size, cells, seed=0):
    r = rng(seed)
    g = r.random((cells + 1, cells + 1)).astype(np.float32)
    xs = np.linspace(0, cells, size, endpoint=False, dtype=np.float32)
    ys = np.linspace(0, cells, size, endpoint=False, dtype=np.float32)
    x, y = np.meshgrid(xs, ys)
    x0 = np.floor(x).astype(int); y0 = np.floor(y).astype(int)
    fx = x - x0; fy = y - y0
    fx = fx * fx * (3 - 2 * fx); fy = fy * fy * (3 - 2 * fy)
    v00 = g[y0, x0]; v10 = g[y0, x0 + 1]
    v01 = g[y0 + 1, x0]; v11 = g[y0 + 1, x0 + 1]
    return (v00 * (1 - fx) + v10 * fx) * (1 - fy) + (v01 * (1 - fx) + v11 * fx) * fy

def fbm(size, octaves, base=4, seed=0, persistence=0.5):
    out = np.zeros((size, size), np.float32)
    amp = 1.0; total = 0.0
    for o in range(octaves):
        out += amp * value_noise(size, base * (2 ** o), seed + o * 17)
        total += amp; amp *= persistence
    return out / total

def height_to_normal(h, strength=2.0):
    # wrap gradients
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * strength
    dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * strength
    n = np.dstack([-dx, -dy, np.ones_like(h)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return np.clip(n * 0.5 + 0.5, 0, 1)

def save_rgb(path, arr):
    arr = np.clip(arr, 0, 1)
    Image.fromarray((arr * 255 + 0.5).astype(np.uint8), 'RGB').save(path, optimize=True)

def save_gray(path, arr):
    arr = np.clip(arr, 0, 1)
    if arr.ndim == 3:
        arr = arr[..., 0]
    Image.fromarray((arr * 255 + 0.5).astype(np.uint8), 'L').save(path, optimize=True)

def colorize(t, c0, c1):
    c0 = np.array(c0, np.float32) / 255.0
    c1 = np.array(c1, np.float32) / 255.0
    return c0[None, None, :] * (1 - t[..., None]) + c1[None, None, :] * t[..., None]

def main(outdir):
    os.makedirs(outdir, exist_ok=True)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / S
    # ---------------- Skin ----------------
    # near-uniform skin tone with fine pores / subtle subsurface variation so UV islands blend
    n1 = fbm(S, 5, 6, 101)
    n2 = fbm(S, 4, 24, 202)
    pores = value_noise(S, 180, 303)
    base_col = np.array((188, 130, 108), np.float32) / 255.0
    base = base_col[None, None, :] * (0.985 + 0.02 * n1[..., None] + 0.012 * (n2[..., None] - 0.5))
    # sparse freckles
    freck = (value_noise(S, 220, 404) > 0.88).astype(np.float32) * 0.05
    base -= freck[..., None] * np.array([0.05, 0.075, 0.06])
    save_rgb(os.path.join(outdir, 'T_Skin_BaseColor.png'), base)
    rough = np.clip(0.52 + 0.06 * n1 + 0.05 * (pores - 0.5), 0.35, 0.72)
    save_gray(os.path.join(outdir, 'T_Skin_Roughness.png'), rough)
    metal = np.zeros((S, S), np.float32)
    orm = np.dstack([np.ones_like(rough), rough, metal])
    save_rgb(os.path.join(outdir, 'T_Skin_ORM.png'), orm)
    height = 0.65 * pores + 0.35 * n2
    save_rgb(os.path.join(outdir, 'T_Skin_Normal.png'), height_to_normal(height, 0.5))
    save_rgb(os.path.join(outdir, 'T_Skin_Emissive.png'), np.zeros((S, S, 3), np.float32))

    # ---------------- Suit (technical fabric) ----------------
    # fine diagonal ripstop / weave, no large plaid panels
    weave_u = (np.sin((xx + yy) * 2 * math.pi * 180) * 0.5 + 0.5)
    weave_v = (np.sin((xx - yy) * 2 * math.pi * 180) * 0.5 + 0.5)
    weave = (weave_u * 0.55 + weave_v * 0.45)
    # very subtle seam bands
    panels_x = np.abs(((xx * 6) % 1.0) - 0.5)
    seam = np.exp(-((panels_x - 0.5) ** 2) / 0.0006)
    n = fbm(S, 4, 8, 505)
    t = np.clip(0.30 + 0.42 * n + 0.14 * weave, 0, 1)
    base = colorize(t, (19, 23, 32), (36, 42, 57))
    base = base * (1 - 0.10 * seam[..., None])
    base += np.array([0.018, 0.022, 0.032]) * (weave[..., None] - 0.5)
    save_rgb(os.path.join(outdir, 'T_Suit_BaseColor.png'), base)
    rough = np.clip(0.72 + 0.14 * (1 - weave) + 0.05 * n + 0.05 * seam, 0.45, 0.95)
    metal = np.clip(0.04 + 0.015 * weave, 0, 1)
    save_gray(os.path.join(outdir, 'T_Suit_Roughness.png'), rough)
    save_rgb(os.path.join(outdir, 'T_Suit_ORM.png'), np.dstack([np.ones_like(rough), rough, metal]))
    height = 0.50 * weave + 0.35 * n - 0.15 * seam
    save_rgb(os.path.join(outdir, 'T_Suit_Normal.png'), height_to_normal(height, 1.0))
    save_rgb(os.path.join(outdir, 'T_Suit_Emissive.png'), np.zeros((S, S, 3), np.float32))

    # ---------------- Armor (dark composite/metal) ----------------
    n1 = fbm(S, 5, 8, 606)
    n2 = fbm(S, 3, 32, 707)
    # panel grid
    gx = np.abs(((xx * 4) % 1.0) - 0.5); gy = np.abs(((yy * 4) % 1.0) - 0.5)
    grid = np.maximum(np.exp(-(gx ** 2) / 0.0015), np.exp(-(gy ** 2) / 0.0015))
    # fine hex/diamond micro etch
    micro = np.abs(((xx * 48 + yy * 48) % 1.0) - 0.5)
    microline = np.exp(-(micro ** 2) / 0.002)
    # scratches
    r = rng(808)
    scratch = np.zeros((S, S), np.float32)
    for _ in range(70):
        x0, y0 = r.random(2) * S
        ang = r.uniform(0, math.pi)
        ln = r.uniform(40, 320)
        th = r.uniform(0.6, 1.2)
        t = np.linspace(-ln / 2, ln / 2, int(ln))
        sx = (x0 + np.cos(ang) * t).astype(int) % S
        sy = (y0 + np.sin(ang) * t).astype(int) % S
        scratch[sy, sx] = np.maximum(scratch[sy, sx], r.uniform(0.2, 0.7))
    # slight blur
    scratch = (np.roll(scratch, 1, 0) + scratch + np.roll(scratch, -1, 0)) / 3.0
    t = np.clip(0.35 + 0.3 * n1 + 0.10 * microline, 0, 1)
    base = colorize(t, (36, 41, 48), (72, 80, 92))
    base = base * (1 - 0.55 * grid[..., None]) + np.array([0.08, 0.09, 0.11]) * scratch[..., None]
    save_rgb(os.path.join(outdir, 'T_Armor_BaseColor.png'), base)
    rough = np.clip(0.30 + 0.20 * n2 + 0.30 * grid + 0.18 * scratch, 0.12, 0.8)
    metal = np.clip(0.82 - 0.25 * scratch + 0.1 * n1, 0, 1)
    save_gray(os.path.join(outdir, 'T_Armor_Roughness.png'), rough)
    save_rgb(os.path.join(outdir, 'T_Armor_ORM.png'), np.dstack([np.ones_like(rough), rough, metal]))
    height = 0.5 * n2 + 0.25 * microline - 0.7 * grid - 0.45 * scratch
    save_rgb(os.path.join(outdir, 'T_Armor_Normal.png'), height_to_normal(height, 1.8))
    save_rgb(os.path.join(outdir, 'T_Armor_Emissive.png'), np.zeros((S, S, 3), np.float32))

    # ---------------- Cyber Metal (brushed steel) ----------------
    streak = value_noise(S, 4, 909)
    streak = np.repeat(streak[:1, :], S, axis=0)  # horizontal stretch
    # directional brushed pattern: average shifted rows
    r = rng(1001)
    br = np.zeros((S, S), np.float32)
    for k in range(8):
        br += np.repeat(r.random((S, 1)).astype(np.float32), S, axis=1)
    br /= 8.0
    br = (br + np.repeat(value_noise(S, 128, 1111)[:1, :], S, axis=0)) * 0.5
    n = fbm(S, 3, 10, 1212)
    t = np.clip(0.25 + 0.35 * n + 0.30 * br, 0, 1)
    base = colorize(t, (58, 65, 74), (128, 138, 150))
    # engraved channels along y every 0.25
    ch = np.exp(-((np.abs(((yy * 4) % 1.0) - 0.5) - 0.46) ** 2) / 0.0008)
    base *= (1 - 0.4 * ch[..., None])
    save_rgb(os.path.join(outdir, 'T_CyberMetal_BaseColor.png'), base)
    rough = np.clip(0.22 + 0.16 * n + 0.18 * br + 0.2 * ch, 0.08, 0.75)
    metal = np.clip(0.95 - 0.08 * ch, 0, 1)
    save_gray(os.path.join(outdir, 'T_CyberMetal_Roughness.png'), rough)
    save_rgb(os.path.join(outdir, 'T_CyberMetal_ORM.png'), np.dstack([np.ones_like(rough), rough, metal]))
    height = 0.4 * br + 0.3 * n - 0.5 * ch
    save_rgb(os.path.join(outdir, 'T_CyberMetal_Normal.png'), height_to_normal(height, 1.5))
    save_rgb(os.path.join(outdir, 'T_CyberMetal_Emissive.png'), np.zeros((S, S, 3), np.float32))

    # ---------------- Accent emissive pattern ----------------
    # segmented energy conduits
    u = np.abs(((xx * 8) % 1.0) - 0.5)
    v = np.abs(((yy * 8) % 1.0) - 0.5)
    cells = np.maximum(np.exp(-(u ** 2) / 0.004), np.exp(-(v ** 2) / 0.004))
    bars = (np.sin(yy * 2 * math.pi * 24) * 0.5 + 0.5) ** 8
    pat = np.clip(0.65 * cells + 0.55 * bars * (0.4 + 0.6 * value_noise(S, 12, 1313)), 0, 1)
    # grayscale pattern (tinted by material parameter)
    accent_gray = np.dstack([pat, pat, pat])
    save_rgb(os.path.join(outdir, 'T_Accent_BaseColor.png'), np.clip(0.35 + 0.65 * pat, 0, 1)[..., None] * np.ones(3))
    save_rgb(os.path.join(outdir, 'T_Accent_Emissive.png'), accent_gray)
    rough = np.clip(0.25 + 0.3 * (1 - pat), 0.05, 0.8)
    save_gray(os.path.join(outdir, 'T_Accent_Roughness.png'), rough)
    save_rgb(os.path.join(outdir, 'T_Accent_ORM.png'), np.dstack([np.ones_like(rough), rough, np.zeros_like(rough)]))
    save_rgb(os.path.join(outdir, 'T_Accent_Normal.png'), height_to_normal(pat, 1.2))

    # ---------------- Hair ----------------
    r = rng(1414)
    strands = np.zeros((S, S), np.float32)
    for k in range(900):
        x0 = r.uniform(0, S)
        w = r.uniform(0.4, 1.6)
        curve = r.uniform(-0.00015, 0.00015)
        xpos = (x0 + curve * (np.arange(S) - S / 2) ** 2)
        xs = xpos.astype(int) % S
        val = r.uniform(0.3, 1.0)
        strands[np.arange(S), xs] += val
    strands = np.clip(strands / 3.0, 0, 1)
    n = fbm(S, 3, 12, 1515)
    base = colorize(np.clip(0.10 + 0.35 * strands + 0.25 * n, 0, 1), (5, 7, 10), (24, 28, 38))
    save_rgb(os.path.join(outdir, 'T_Hair_BaseColor.png'), base)
    rough = np.clip(0.38 + 0.25 * n + 0.1 * (1 - strands), 0.2, 0.8)
    save_gray(os.path.join(outdir, 'T_Hair_Roughness.png'), rough)
    save_rgb(os.path.join(outdir, 'T_Hair_ORM.png'), np.dstack([np.ones_like(rough), rough, np.clip(0.15 * strands, 0, 1)]))
    save_rgb(os.path.join(outdir, 'T_Hair_Normal.png'), height_to_normal(strands * 0.7 + n * 0.3, 1.3))
    save_rgb(os.path.join(outdir, 'T_Hair_Emissive.png'), np.zeros((S, S, 3), np.float32))

    # ---------------- Eye / teeth white ----------------
    n = fbm(S, 3, 16, 1616)
    base = colorize(0.15 * n, (222, 224, 216), (242, 242, 235))
    save_rgb(os.path.join(outdir, 'T_EyeTeeth_BaseColor.png'), base)
    rough = np.clip(0.18 + 0.10 * n, 0.05, 0.4)
    save_gray(os.path.join(outdir, 'T_EyeTeeth_Roughness.png'), rough)
    save_rgb(os.path.join(outdir, 'T_EyeTeeth_ORM.png'), np.dstack([np.ones_like(rough), rough, np.zeros_like(rough)]))
    save_rgb(os.path.join(outdir, 'T_EyeTeeth_Normal.png'), height_to_normal(n, 0.4))
    save_rgb(os.path.join(outdir, 'T_EyeTeeth_Emissive.png'), np.zeros((S, S, 3), np.float32))

    # ---------------- Mouth atlas (2x2 tiles) ----------------
    # Quadrants: (u<.5,v<.5) lips; (u>.5,v<.5) tongue; (u<.5,v>.5) cavity; (u>.5,v>.5) gums/teeth shadow
    m = np.zeros((S, S, 3), np.float32)
    noise = fbm(S, 4, 10, 1717)
    # lips top-left
    lip = colorize(0.4 * noise, (128, 68, 72), (176, 100, 105))
    # subtle vert lines
    crease = (np.sin(xx * 2 * math.pi * 160) * 0.5 + 0.5) ** 4
    lip *= (1 - 0.12 * crease[..., None])
    m[:S // 2, :S // 2] = lip[:S // 2, :S // 2]
    # tongue top-right
    tongue = colorize(0.5 * noise, (140, 56, 58), (196, 92, 96))
    m[:S // 2, S // 2:] = tongue[:S // 2, S // 2:]
    # cavity bottom-left
    cav = colorize(0.3 * noise, (16, 5, 7), (46, 14, 18))
    m[S // 2:, :S // 2] = cav[S // 2:, :S // 2]
    # gums bottom-right
    gum = colorize(0.4 * noise, (120, 52, 58), (158, 78, 82))
    m[S // 2:, S // 2:] = gum[S // 2:, S // 2:]
    save_rgb(os.path.join(outdir, 'T_Mouth_BaseColor.png'), m)
    mr = np.clip(0.42 + 0.2 * noise, 0.2, 0.8)
    # wet cavity/tongue slightly smoother
    mr[S // 2:, S // 2:] *= 0.75
    save_gray(os.path.join(outdir, 'T_Mouth_Roughness.png'), mr)
    save_rgb(os.path.join(outdir, 'T_Mouth_ORM.png'), np.dstack([np.ones_like(mr), mr, np.zeros_like(mr)]))
    save_rgb(os.path.join(outdir, 'T_Mouth_Normal.png'), height_to_normal(noise, 0.8))
    save_rgb(os.path.join(outdir, 'T_Mouth_Emissive.png'), np.zeros((S, S, 3), np.float32))

    print("Textures written to", outdir)

if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), '..', 'textures')
    main(os.path.abspath(out))
