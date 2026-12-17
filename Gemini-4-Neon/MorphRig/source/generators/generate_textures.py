#!/usr/bin/env python3
"""Generate procedural PBR texture maps for MorphRig Operative (7 material slots + Team A/B variants)."""

import math
import shutil
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
SRC_TEX = ROOT / "source" / "textures"
EXP_TEX = ROOT / "export" / "textures"


def save_png(arr: np.ndarray, path: Path) -> None:
    arr_u8 = np.clip(np.round(arr * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(arr_u8).save(path, optimize=True)


def height_to_normal(height: np.ndarray, strength: float = 2.0) -> np.ndarray:
    """Convert grayscale [0,1] heightmap to tangent-space RGB normal map in [0,1]."""
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = dy  # DirectX/UE friendly green-up or OpenGL; Blender Normal Map handles well, UE flips G if needed
    nz = np.ones_like(height)
    length = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-8
    nx /= length
    ny /= length
    nz /= length
    return np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1)


def value_noise_2d(h: int, w: int, grid_y: int, grid_x: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    coarse = rng.random((grid_y, grid_x), dtype=np.float32)
    img = Image.fromarray((coarse * 255).astype(np.uint8)).resize((w, h), Image.Resampling.BICUBIC)
    return np.asarray(img, dtype=np.float32) / 255.0


def fbm_2d(h: int, w: int, octaves: list[tuple[int, float]], seed: int = 42) -> np.ndarray:
    acc = np.zeros((h, w), dtype=np.float32)
    wt_sum = 0.0
    for i, (g, wt) in enumerate(octaves):
        acc += value_noise_2d(h, w, g, g, seed + i * 31) * wt
        wt_sum += wt
    return acc / max(1e-6, wt_sum)


def gen_skin_textures() -> None:
    """2048x2048 Skin PBR maps.
    UV Convention (matched exactly by build_character.py):
      Face cylindrical unwrap occupies U in [0.0, 0.55], V in [0.0, 1.0] (PIL y=0 is V=1 top!).
      Front of face centered at U = 0.275.
        Eyes at U = 0.275 +/- 0.048, V = 0.62
        Brows at U = 0.275 +/- 0.050, V = 0.695
        Nose at U = 0.275, V = 0.52..0.61
        Lips at U = 0.275, V = 0.405
        Cheeks at U = 0.275 +/- 0.085, V = 0.53
        Cyber-temple lines at U = 0.275 +/- 0.125, V = 0.57..0.68
      Hands & organic left arm occupy U in [0.55, 1.0].
    """
    S = 2048
    u = np.linspace(0.0, 1.0, S, dtype=np.float32)[None, :]
    v = np.linspace(1.0, 0.0, S, dtype=np.float32)[:, None]  # V=1 top, V=0 bottom

    # Subtle organic pore/melanin micro-variation
    pores = fbm_2d(S, S, [(16, 0.35), (64, 0.35), (256, 0.20), (512, 0.10)], seed=101)
    fine_pores = value_noise_2d(S, S, 512, 512, seed=102)

    # Warm olive-neutral realistic skin base
    base_r = np.full((S, S), 0.76, dtype=np.float32) + (pores - 0.5) * 0.05
    base_g = np.full((S, S), 0.58, dtype=np.float32) + (pores - 0.5) * 0.045
    base_b = np.full((S, S), 0.47, dtype=np.float32) + (pores - 0.5) * 0.04

    rough = np.full((S, S), 0.48, dtype=np.float32) + (fine_pores - 0.5) * 0.06
    metal = np.zeros((S, S), dtype=np.float32)
    ao = np.ones((S, S), dtype=np.float32)
    height = 0.5 + (fine_pores - 0.5) * 0.14

    def gauss(uc: float, vc: float, su: float, sv: float) -> np.ndarray:
        return np.exp(-0.5 * (((u - uc) / su) ** 2 + ((v - vc) / sv) ** 2))

    # Cheek warmth & nose bridge/tip blush
    face_cx = 0.275
    cheek_blush = gauss(face_cx - 0.072, 0.53, 0.045, 0.055) + gauss(face_cx + 0.072, 0.53, 0.045, 0.055)
    nose_warm = gauss(face_cx, 0.525, 0.020, 0.032)
    forehead_hi = gauss(face_cx, 0.76, 0.095, 0.065)
    base_r += cheek_blush * 0.07 + nose_warm * 0.04 + forehead_hi * 0.02
    base_g += cheek_blush * -0.02 + forehead_hi * 0.015
    base_b += cheek_blush * -0.02 + forehead_hi * 0.01
    rough -= (forehead_hi * 0.06 + nose_warm * 0.07)

    # Subtle eye socket shading & eyeliner (smooth, natural — 3D sculpted brows sit cleanly over brow ridge!)
    for side in (-1.0, 1.0):
        ex = face_cx + side * 0.052
        ey = 0.635
        socket = gauss(ex, ey, 0.036, 0.030)
        base_r -= socket * 0.06
        base_g -= socket * 0.065
        base_b -= socket * 0.055
        ao -= socket * 0.14
        # Soft brow-arch under-shadow (no jagged hatch lines!)
        du = (u - (face_cx + side * 0.054)) * side
        arch_v = 0.708 + 0.012 * np.cos((du / 0.038) * 1.4) - 0.005 * np.maximum(0.0, du / 0.035)
        brow_mask = np.exp(-0.5 * ((du / 0.032) ** 2 + ((v - arch_v) / 0.007) ** 2)) * 0.42
        base_r = base_r * (1.0 - brow_mask) + 0.24 * brow_mask
        base_g = base_g * (1.0 - brow_mask) + 0.18 * brow_mask
        base_b = base_b * (1.0 - brow_mask) + 0.16 * brow_mask

    # Natural sculpted lips (aligned cleanly to Z=1.628 -> V=0.455!)
    du_lip = u - face_cx
    upper_lip_v = 0.464 + 0.004 * np.cos(du_lip / 0.014 * math.pi) * np.exp(-(du_lip / 0.028) ** 2)
    upper_lip = np.exp(-0.5 * ((du_lip / 0.038) ** 2 + ((v - upper_lip_v) / 0.010) ** 2))
    lower_lip = np.exp(-0.5 * ((du_lip / 0.034) ** 2 + ((v - 0.444) / 0.012) ** 2))
    lip_mask = np.clip((upper_lip + lower_lip) * 1.05, 0.0, 1.0)
    base_r = base_r * (1.0 - lip_mask * 0.68) + 0.66 * (lip_mask * 0.68)
    base_g = base_g * (1.0 - lip_mask * 0.68) + 0.35 * (lip_mask * 0.68)
    base_b = base_b * (1.0 - lip_mask * 0.68) + 0.34 * (lip_mask * 0.68)
    rough = rough * (1.0 - lip_mask) + 0.32 * lip_mask

    # Subtle cyber-temple neural seam inlays on both temples (cyberpunk signature without covering face!)
    for side in (-1.0, 1.0):
        tx = face_cx + side * 0.128
        seam1 = np.exp(-0.5 * (((u - tx) / 0.0022) ** 2)) * ((v > 0.55) & (v < 0.70)).astype(np.float32)
        seam2 = np.exp(-0.5 * (((v - 0.625) / 0.0022) ** 2)) * (
            ((u > min(tx, tx - side * 0.035)) & (u < max(tx, tx - side * 0.035)))
        ).astype(np.float32)
        node = gauss(tx - side * 0.035, 0.625, 0.0055, 0.0055)
        cyber = np.clip(seam1 + seam2 + node, 0.0, 1.0)
        base_r = base_r * (1.0 - cyber) + 0.24 * cyber
        base_g = base_g * (1.0 - cyber) + 0.28 * cyber
        base_b = base_b * (1.0 - cyber) + 0.34 * cyber
        metal = np.maximum(metal, cyber * 0.85)
        rough = rough * (1.0 - cyber) + 0.26 * cyber
        height -= cyber * 0.22
        ao -= cyber * 0.25

    # Hands & left organic forearm tonal shading (U > 0.55)
    hand_zone = (u > 0.55).astype(np.float32)
    knuckle_warm = hand_zone * (0.5 + 0.5 * np.sin(v * math.pi * 8.0)) * 0.03
    base_r += knuckle_warm
    base_g -= knuckle_warm * 0.35

    bc = np.stack([base_r, base_g, base_b], axis=-1)
    nrm = height_to_normal(height, strength=1.8)
    orm = np.stack([np.clip(ao, 0.3, 1.0), np.clip(rough, 0.15, 0.9), np.clip(metal, 0.0, 1.0)], axis=-1)

    save_png(bc, SRC_TEX / "T_Skin_BaseColor.png")
    save_png(nrm, SRC_TEX / "T_Skin_Normal.png")
    save_png(orm, SRC_TEX / "T_Skin_ORM.png")


def gen_eye_textures() -> None:
    """1024x1024 Eye iris/sclera texture with crisp cyber-teal/amber radial iris."""
    S = 1024
    y, x = np.mgrid[0:S, 0:S].astype(np.float32)
    nx = (x / (S - 1) - 0.5) * 2.0
    ny = (y / (S - 1) - 0.5) * 2.0
    r = np.sqrt(nx * nx + ny * ny)
    ang = np.arctan2(ny, nx)

    # Sclera: off-white with subtle outer pink shadow
    bc_r = np.full((S, S), 0.91, dtype=np.float32) - np.clip((r - 0.42) * 0.22, 0.0, 0.15)
    bc_g = np.full((S, S), 0.89, dtype=np.float32) - np.clip((r - 0.42) * 0.30, 0.0, 0.22)
    bc_b = np.full((S, S), 0.87, dtype=np.float32) - np.clip((r - 0.42) * 0.28, 0.0, 0.20)

    # Iris radius ~0.46, pupil radius ~0.18 (rich lifelike proportions!)
    iris_mask = np.clip((0.46 - r) / 0.028, 0.0, 1.0)
    limbal = np.exp(-((r - 0.435) / 0.035) ** 2)
    fibers = (
        0.5
        + 0.25 * np.sin(ang * 42.0 + r * 14.0)
        + 0.15 * np.sin(ang * 79.0 - r * 22.0)
        + 0.10 * np.cos(ang * 19.0)
    )
    inner_ring = np.exp(-((r - 0.24) / 0.055) ** 2)

    # Rich deep teal-sapphire iris with subtle amber inner ring & strong dark limbal ring
    ir_r = 0.06 + 0.10 * fibers + 0.32 * inner_ring
    ir_g = 0.32 + 0.24 * fibers + 0.22 * inner_ring
    ir_b = 0.44 + 0.28 * fibers - 0.10 * inner_ring

    ir_r *= (1.0 - 0.78 * limbal)
    ir_g *= (1.0 - 0.72 * limbal)
    ir_b *= (1.0 - 0.62 * limbal)

    bc_r = bc_r * (1.0 - iris_mask) + ir_r * iris_mask
    bc_g = bc_g * (1.0 - iris_mask) + ir_g * iris_mask
    bc_b = bc_b * (1.0 - iris_mask) + ir_b * iris_mask

    # Crisp dark pupil
    pupil_mask = np.clip((0.185 - r) / 0.018, 0.0, 1.0)
    bc_r *= (1.0 - pupil_mask * 0.96)
    bc_g *= (1.0 - pupil_mask * 0.96)
    bc_b *= (1.0 - pupil_mask * 0.96)

    bc = np.stack([bc_r, bc_g, bc_b], axis=-1)
    orm = np.zeros((S, S, 3), dtype=np.float32)
    orm[..., 0] = 1.0 - np.clip((r - 0.5) * 0.4, 0.0, 0.25)  # AO
    orm[..., 1] = 0.07  # glossy wet eye
    orm[..., 2] = 0.0

    save_png(bc, SRC_TEX / "T_Eyes_BaseColor.png")
    save_png(orm, SRC_TEX / "T_Eyes_ORM.png")


def gen_hair_textures() -> None:
    """1024x1024 Anisotropic cyberpunk dark obsidian-indigo hair strands."""
    S = 1024
    u = np.linspace(0.0, 1.0, S, dtype=np.float32)[None, :]
    v = np.linspace(1.0, 0.0, S, dtype=np.float32)[:, None]

    # High-frequency vertical hair strands along V
    rng = np.random.default_rng(203)
    strand_1d = rng.random(S, dtype=np.float32)
    # Smooth slightly along U
    k = np.array([0.15, 0.2, 0.3, 0.2, 0.15], dtype=np.float32)
    strand_1d = np.convolve(np.pad(strand_1d, 2, mode="wrap"), k, mode="valid")
    wave = 0.5 + 0.5 * np.sin(u * 240.0 + np.sin(v * 9.0) * 1.2)
    strands = 0.6 * strand_1d[None, :] + 0.4 * wave

    # Dark charcoal-indigo hair with root darkening and subtle sheen toward tips
    root_ao = np.clip(0.55 + 0.55 * v, 0.55, 1.0)
    tip_tint = np.clip((v - 0.65) / 0.35, 0.0, 1.0)
    bc_r = (0.07 + 0.05 * strands) * root_ao + 0.02 * tip_tint
    bc_g = (0.08 + 0.06 * strands) * root_ao + 0.05 * tip_tint
    bc_b = (0.12 + 0.08 * strands) * root_ao + 0.09 * tip_tint

    height = strands
    nrm = height_to_normal(height, strength=3.0)
    rough = 0.32 + 0.18 * (1.0 - strands)
    orm = np.stack([np.broadcast_to(root_ao, rough.shape), rough, np.zeros_like(rough)], axis=-1)

    save_png(np.stack([bc_r, bc_g, bc_b], axis=-1), SRC_TEX / "T_Hair_BaseColor.png")
    save_png(nrm, SRC_TEX / "T_Hair_Normal.png")
    save_png(orm, SRC_TEX / "T_Hair_ORM.png")


def gen_mouth_textures() -> None:
    """1024x1024 Teeth, Gums, Tongue, and Dark Inner Mouth Cavity."""
    S = 1024
    u = np.linspace(0.0, 1.0, S, dtype=np.float32)[None, :]
    v = np.linspace(1.0, 0.0, S, dtype=np.float32)[:, None]
    noise = fbm_2d(S, S, [(16, 0.5), (64, 0.3), (256, 0.2)], seed=304)

    bc = np.zeros((S, S, 3), dtype=np.float32)
    rough = np.full((S, S), 0.28, dtype=np.float32)
    ao = np.ones((S, S), dtype=np.float32)

    # Default dark mouth interior (bottom-right: U >= 0.5, V < 0.5)
    bc[..., 0] = 0.14 + noise * 0.03
    bc[..., 1] = 0.04 + noise * 0.015
    bc[..., 2] = 0.05 + noise * 0.015

    # Tongue (bottom-left: U < 0.5, V < 0.5)
    t_mask = (u < 0.5) & (v < 0.5)
    sulcus = np.exp(-((u - 0.25) / 0.018) ** 2) * 0.12
    bc[..., 0] = np.where(t_mask, 0.62 - sulcus + noise * 0.07, bc[..., 0])
    bc[..., 1] = np.where(t_mask, 0.26 - sulcus * 0.6 + noise * 0.04, bc[..., 1])
    bc[..., 2] = np.where(t_mask, 0.28 - sulcus * 0.6 + noise * 0.04, bc[..., 2])
    rough = np.where(t_mask, 0.24, rough)

    # Teeth & Gums (top half: V >= 0.5)
    # V in [0.5, 0.72] gums, [0.72, 1.0] ivory teeth with vertical tooth gaps
    gum_mask = (v >= 0.5) & (v < 0.68)
    tooth_mask = v >= 0.68
    tooth_gap = (np.abs(np.sin(u * math.pi * 12.0)) < 0.10).astype(np.float32) * 0.16
    bc[..., 0] = np.where(gum_mask, 0.66 + noise * 0.05, bc[..., 0])
    bc[..., 1] = np.where(gum_mask, 0.31 + noise * 0.03, bc[..., 1])
    bc[..., 2] = np.where(gum_mask, 0.33 + noise * 0.03, bc[..., 2])

    bc[..., 0] = np.where(tooth_mask, 0.90 - tooth_gap, bc[..., 0])
    bc[..., 1] = np.where(tooth_mask, 0.87 - tooth_gap, bc[..., 1])
    bc[..., 2] = np.where(tooth_mask, 0.79 - tooth_gap, bc[..., 2])
    rough = np.where(tooth_mask, 0.18, rough)
    ao = np.where(tooth_mask, 1.0 - tooth_gap * 1.4, ao)

    orm = np.stack([np.clip(ao, 0.3, 1.0), rough, np.zeros_like(rough)], axis=-1)
    save_png(bc, SRC_TEX / "T_Mouth_BaseColor.png")
    save_png(orm, SRC_TEX / "T_Mouth_ORM.png")


def gen_suit_textures() -> None:
    """2048x2048 Fitted Tactical Ballistic Undersuit, Trousers & Boots."""
    S = 2048
    u = np.linspace(0.0, 1.0, S, dtype=np.float32)[None, :]
    v = np.linspace(1.0, 0.0, S, dtype=np.float32)[:, None]

    # Hexagonal / diamond ballistic micro-weave pattern
    freq = 128.0
    w1 = np.sin((u * freq + v * freq) * math.pi)
    w2 = np.sin((u * freq - v * freq) * math.pi)
    weave = 0.5 + 0.25 * w1 * w2 + 0.25 * np.cos(u * freq * 2.0 * math.pi) * 0.3

    # Subtle panel seams & tactical ribbing
    seam_u = (np.abs(((u * 8.0) % 1.0) - 0.5) < 0.008).astype(np.float32)
    seam_v = (np.abs(((v * 8.0) % 1.0) - 0.5) < 0.008).astype(np.float32)
    seams = np.clip(seam_u + seam_v, 0.0, 1.0)

    macro = fbm_2d(S, S, [(8, 0.4), (32, 0.4), (128, 0.2)], seed=405)

    # Rich dark graphite-slate undersuit with subtle blue-grey cool undertone
    bc_r = 0.12 + 0.045 * weave + 0.03 * (macro - 0.5) - 0.04 * seams
    bc_g = 0.135 + 0.050 * weave + 0.03 * (macro - 0.5) - 0.045 * seams
    bc_b = 0.165 + 0.055 * weave + 0.035 * (macro - 0.5) - 0.05 * seams

    # Subtle tech-panel darker charcoal blocks
    panel_dark = (((u * 4.0).astype(np.int32) + (v * 4.0).astype(np.int32)) % 2 == 0).astype(np.float32)
    bc_r += panel_dark * 0.025
    bc_g += panel_dark * 0.028
    bc_b += panel_dark * 0.034

    height = 0.5 + 0.35 * weave - 0.40 * seams
    nrm = height_to_normal(height, strength=3.2)
    ao = 0.88 + 0.12 * weave - 0.32 * seams
    rough = 0.68 - 0.12 * weave + 0.12 * seams - 0.06 * panel_dark
    metal = np.full((S, S), 0.06, dtype=np.float32) + 0.12 * seams

    save_png(np.stack([bc_r, bc_g, bc_b], axis=-1), SRC_TEX / "T_Suit_BaseColor.png")
    save_png(nrm, SRC_TEX / "T_Suit_Normal.png")
    save_png(np.stack([np.clip(ao, 0.25, 1.0), np.clip(rough, 0.3, 0.92), np.clip(metal, 0.0, 1.0)], axis=-1),
             SRC_TEX / "T_Suit_ORM.png")


def gen_armor_cyber_textures() -> None:
    """2048x2048 Hard-surface Ceramic Armor, Cybernetic Right Forearm, Emitter, Blade, Power Cell & Beacon."""
    S = 2048
    u = np.linspace(0.0, 1.0, S, dtype=np.float32)[None, :]
    v = np.linspace(1.0, 0.0, S, dtype=np.float32)[:, None]

    # Fine brushed titanium streaks + macro ceramic weathering
    brush = fbm_2d(S, S, [(16, 0.2), (128, 0.4), (512, 0.4)], seed=506)
    brush_h = np.mean(brush.reshape(S, 32, -1), axis=2, keepdims=True)
    brush_streaks = np.repeat(brush_h, S // 32, axis=2).reshape(S, S)
    grime = fbm_2d(S, S, [(8, 0.5), (32, 0.3), (128, 0.2)], seed=507)

    # Panel lines (clean machined armor grid)
    g4_u = np.abs(((u * 4.0) % 1.0) - 0.5)
    g4_v = np.abs(((v * 4.0) % 1.0) - 0.5)
    groove = ((g4_u < 0.005) | (g4_v < 0.005)).astype(np.float32)
    edge_hi = (((g4_u >= 0.005) & (g4_u < 0.013)) | ((g4_v >= 0.005) & (g4_v < 0.013))).astype(np.float32)

    # Diagonal carbon-weave sub-zone on half the UV tiles (for cybernetic internals & inlays)
    carbon_zone = (u > 0.5).astype(np.float32)
    carbon_pat = 0.5 + 0.5 * np.sin((u + v) * 260.0) * np.cos((u - v) * 260.0)

    # Base: Sleek satin titanium-ceramic slate (#2F3744) on U<=0.5, dark brushed titanium-carbon on U>0.5
    bc_r = np.where(carbon_zone > 0.5, 0.16 + 0.08 * carbon_pat, 0.24 + 0.06 * brush_streaks)
    bc_g = np.where(carbon_zone > 0.5, 0.18 + 0.09 * carbon_pat, 0.27 + 0.065 * brush_streaks)
    bc_b = np.where(carbon_zone > 0.5, 0.22 + 0.10 * carbon_pat, 0.32 + 0.075 * brush_streaks)

    # Edge wear highlights & recessed panel darkening
    bc_r = bc_r * (1.0 - groove * 0.65) + edge_hi * 0.12 + (grime - 0.5) * 0.04
    bc_g = bc_g * (1.0 - groove * 0.65) + edge_hi * 0.13 + (grime - 0.5) * 0.04
    bc_b = bc_b * (1.0 - groove * 0.65) + edge_hi * 0.15 + (grime - 0.5) * 0.04

    # Add crisp machined bolt/rivet circles near panel corners using PIL
    bolt_img = Image.new("L", (S, S), 128)
    draw = ImageDraw.Draw(bolt_img)
    step = S // 4
    for iy in range(4):
        for ix in range(4):
            for ox, oy in [(28, 28), (step - 28, 28), (28, step - 28), (step - 28, step - 28)]:
                cx, cy = ix * step + ox, iy * step + oy
                draw.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=60, outline=210, width=2)
    # Subtle micro-telemetry stencil bars
    for iy in range(4):
        for ix in range(2):
            bx, by = ix * step + 48, iy * step + step - 46
            for k in range(5):
                draw.rectangle([bx + k * 14, by, bx + k * 14 + 8, by + 16], fill=185)
    bolt_arr = (np.asarray(bolt_img, dtype=np.float32) / 255.0) - 0.5

    height = 0.5 - groove * 0.35 + edge_hi * 0.08 + bolt_arr * 0.55 + carbon_zone * (carbon_pat - 0.5) * 0.12
    nrm = height_to_normal(height, strength=3.6)

    ao = np.clip(1.0 - groove * 0.55 - np.maximum(0.0, -bolt_arr) * 0.7, 0.25, 1.0)
    rough = np.where(carbon_zone > 0.5, 0.30 + 0.12 * (1.0 - carbon_pat), 0.34 + 0.10 * grime)
    rough = np.clip(rough + groove * 0.25 - edge_hi * 0.10, 0.14, 0.85)
    metal = np.where(carbon_zone > 0.5, 0.82, 0.62)
    metal = np.clip(metal + edge_hi * 0.22 - groove * 0.3, 0.0, 1.0)

    # Restrained micro-status LEDs on armor (tiny emissive dots, NOT flood glow)
    em_img = Image.new("RGB", (S, S), (0, 0, 0))
    edraw = ImageDraw.Draw(em_img)
    for iy in range(4):
        for ix in range(4):
            cx, cy = ix * step + step // 2, iy * step + 28
            edraw.rectangle([cx - 18, cy - 4, cx + 18, cy + 4], fill=(120, 210, 255))
    em_arr = np.asarray(em_img.filter(ImageFilter.GaussianBlur(1.5)), dtype=np.float32) / 255.0 * 0.45

    save_png(np.stack([bc_r, bc_g, bc_b], axis=-1), SRC_TEX / "T_Armor_BaseColor.png")
    save_png(nrm, SRC_TEX / "T_Armor_Normal.png")
    save_png(np.stack([ao, rough, metal], axis=-1), SRC_TEX / "T_Armor_ORM.png")
    save_png(em_arr, SRC_TEX / "T_Armor_Emissive.png")


def gen_team_accent_textures() -> None:
    """1024x1024 Team Accent textures with TWO distinct color + geometric emblem variants!
    Team A: Electric Cyan (#00D8FF) + Double-Chevron / Diamond Emblem.
    Team B: Solar Amber (#FF6A14) + Split-Hex / Triple-Bar Emblem.
    Distinguishable by shape/pattern as well as hue!
    """
    S = 1024

    def make_variant(name: str, primary_rgb: tuple[int, int, int], dark_rgb: tuple[int, int, int], shape: str) -> None:
        base = Image.new("RGB", (S, S), dark_rgb)
        em = Image.new("RGB", (S, S), (0, 0, 0))
        bd = ImageDraw.Draw(base)
        ed = ImageDraw.Draw(em)

        # Tile crisp geometric patterns across 4x4 grid so strips, badges, and cores show clear distinct motifs
        cell = S // 4
        for iy in range(4):
            for ix in range(4):
                x0, y0 = ix * cell, iy * cell
                cx, cy = x0 + cell // 2, y0 + cell // 2
                # Border frame
                bd.rectangle([x0 + 8, y0 + 8, x0 + cell - 8, y0 + cell - 8], outline=primary_rgb, width=6)
                ed.rectangle([x0 + 8, y0 + 8, x0 + cell - 8, y0 + cell - 8], outline=primary_rgb, width=4)

                if shape == "chevron":
                    # Double chevron + center diamond (Team A signature)
                    for off in (-36, 18):
                        pts = [
                            (x0 + 36, cy + off + 36),
                            (cx, cy + off - 24),
                            (x0 + cell - 36, cy + off + 36),
                            (x0 + cell - 36, cy + off + 10),
                            (cx, cy + off - 50),
                            (x0 + 36, cy + off + 10),
                        ]
                        bd.polygon(pts, fill=primary_rgb)
                        ed.polygon(pts, fill=primary_rgb)
                    # Bright core bar
                    bd.polygon([(cx, cy + 52), (cx + 22, cy + 74), (cx, cy + 96), (cx - 22, cy + 74)], fill=(230, 252, 255))
                    ed.polygon([(cx, cy + 52), (cx + 22, cy + 74), (cx, cy + 96), (cx - 22, cy + 74)], fill=primary_rgb)
                else:
                    # Hexagon ring + triple vertical tactical bars (Team B signature)
                    rad = 84
                    hex_pts = [
                        (cx + rad * math.cos(math.radians(60 * k + 30)),
                         cy + rad * math.sin(math.radians(60 * k + 30)))
                        for k in range(6)
                    ]
                    bd.polygon(hex_pts, outline=primary_rgb, width=14)
                    ed.polygon(hex_pts, outline=primary_rgb, width=10)
                    for bx in (-36, 0, 36):
                        bd.rectangle([cx + bx - 10, cy - 42, cx + bx + 10, cy + 42], fill=primary_rgb)
                        ed.rectangle([cx + bx - 10, cy - 42, cx + bx + 10, cy + 42], fill=primary_rgb)

        base.save(SRC_TEX / f"T_Team{name}_BaseColor.png", optimize=True)
        em.filter(ImageFilter.GaussianBlur(1.2)).save(SRC_TEX / f"T_Team{name}_Emissive.png", optimize=True)

    make_variant("A", (0, 224, 255), (14, 46, 60), "chevron")
    make_variant("B", (255, 108, 22), (62, 26, 12), "hex")

    # Shared Team Normal & ORM
    u = np.linspace(0.0, 1.0, S, dtype=np.float32)[None, :]
    v = np.linspace(1.0, 0.0, S, dtype=np.float32)[:, None]
    scan = np.broadcast_to(0.5 + 0.15 * np.sin(v * 200.0), (S, S)).copy()
    nrm = height_to_normal(scan, strength=1.2)
    orm = np.stack([np.ones((S, S), dtype=np.float32), np.full((S, S), 0.25, dtype=np.float32), np.full((S, S), 0.35, dtype=np.float32)], axis=-1)
    save_png(nrm, SRC_TEX / "T_Team_Normal.png")
    save_png(orm, SRC_TEX / "T_Team_ORM.png")


def main() -> None:
    SRC_TEX.mkdir(parents=True, exist_ok=True)
    EXP_TEX.mkdir(parents=True, exist_ok=True)
    gen_skin_textures()
    gen_eye_textures()
    gen_hair_textures()
    gen_mouth_textures()
    gen_suit_textures()
    gen_armor_cyber_textures()
    gen_team_accent_textures()

    # Copy all generated textures cleanly into export/textures/
    copied = 0
    for png in sorted(SRC_TEX.glob("*.png")):
        shutil.copy2(png, EXP_TEX / png.name)
        copied += 1
    print(f"Generated and copied {copied} PBR textures to {SRC_TEX} and {EXP_TEX}")


if __name__ == "__main__":
    main()
