"""Procedural texture painter for the MorphRig Operative.

Pure Python (numpy + Pillow); no Blender needed.

usage:
    python3 source/generators/textures.py [--size N] [--only Skin,Suit]
                                         [--out DIR] [--export DIR]
                                         [--report FILE] [--preview DIR]

For every material slot of the character (Skin, Suit, Armor, Hair, Eyes) the
painter rasterises the generated geometry into UV space and writes four maps:

    T_<Name>_BC.png    base colour (sRGB)
    T_<Name>_ORM.png   R = ambient occlusion, G = roughness, B = metallic (linear)
    T_<Name>_N.png     tangent-space normal, OpenGL convention (+Y = +V) (linear)
    T_<Name>_E.png     emissive mask; the material multiplies it by the team
                       accent colour (linear)

plus the two team glyphs T_Accent_Icon.png (chevron, team A) and
T_Accent_Icon_B.png (hexagon, team B).

Everything is derived from the geometry itself (atlas rectangles, per-face
tags, per-vertex paint channels, world position and normals), so the maps stay
in sync with the mesh generators.
"""
import json
import math
import os
import sys
import time

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import skeleton_def as S  # noqa: E402
from meshlib import sstep  # noqa: E402

MATERIALS = ["Skin", "Suit", "Armor", "Hair", "Eyes"]
SIZES = {"Skin": 2048, "Suit": 2048, "Armor": 2048, "Hair": 1024, "Eyes": 1024}
PAINT = ["accent", "blush", "brow", "emis", "lash", "lip", "makeup", "mouth", "nail", "nostril"]
PI = math.pi


# ---------------------------------------------------------------------------
# geometry preparation
# ---------------------------------------------------------------------------
def build_geo(detail=1.0):
    import character
    return character.build(detail)


def triangles(geo):
    """Every face as triangles: (island index, face index, a, b, c)."""
    out = []
    for ii, isl in enumerate(geo.islands):
        for fi, f in enumerate(isl.faces):
            for k in range(1, len(f) - 1):
                out.append((ii, fi, f[0], f[k], f[k + 1]))
    return out


def vertex_normals(geo, V):
    T = np.array([(a, b, c) for _, _, a, b, c in triangles(geo)], dtype=np.int64)
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    N = np.zeros_like(V)
    for k in range(3):
        np.add.at(N, T[:, k], n)
    ln = np.linalg.norm(N, axis=1, keepdims=True)
    ln[ln < 1e-12] = 1.0
    return N / ln


def vertex_curvature(geo, V, N):
    """Mean of dot(n_v, normalize(p_v - p_q)) over the edges of each face.

    Positive on convex ridges (plate edges, knuckles), negative in creases.
    """
    T = np.array([(a, b, c) for _, _, a, b, c in triangles(geo)], dtype=np.int64)
    acc = np.zeros(len(V))
    cnt = np.zeros(len(V))
    for k in range(3):
        a = T[:, k]
        b = T[:, (k + 1) % 3]
        d = V[a] - V[b]
        ln = np.linalg.norm(d, axis=1)
        ok = ln > 1e-9
        d[ok] /= ln[ok][:, None]
        np.add.at(acc, a, np.einsum("ij,ij->i", N[a], d) * ok)
        np.add.at(cnt, a, ok.astype(float))
        np.add.at(acc, b, -np.einsum("ij,ij->i", N[b], d) * ok)
        np.add.at(cnt, b, ok.astype(float))
    cnt[cnt < 1] = 1.0
    return acc / cnt


def _voxelise(V, T, lo, dims, cell):
    occ = np.zeros(dims, dtype=bool)
    P0, P1, P2 = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(P1 - P0, P2 - P0), axis=1)
    nsamp = np.clip(np.ceil(area / (cell * 0.45) ** 2), 1, 48).astype(int)
    k = np.arange(48, dtype=np.float64)
    u = (0.5 + k * 0.7548776662466927) % 1.0
    v = (0.5 + k * 0.5698402909980532) % 1.0
    fold = (u + v) > 1.0
    u = np.where(fold, 1.0 - u, u)
    v = np.where(fold, 1.0 - v, v)
    w = 1.0 - u - v
    pts = (P0[:, None, :] * w[None, :, None] + P1[:, None, :] * u[None, :, None]
           + P2[:, None, :] * v[None, :, None])
    sel = np.arange(48)[None, :] < nsamp[:, None]
    pts = pts[sel]
    idx = np.floor((pts - lo) / cell).astype(np.int64)
    idx = np.clip(idx, 0, np.asarray(dims)[None, :] - 1)
    occ[idx[:, 0], idx[:, 1], idx[:, 2]] = True
    return occ


def _grow(occ):
    out = occ.copy()
    for ax in range(3):
        out |= np.roll(occ, 1, ax) | np.roll(occ, -1, ax)
    return out


def vertex_ao(geo, V, N, used, cell=0.008, ndir=24, steps=7, step=0.012):
    """Ambient occlusion per vertex by marching a hemisphere of rays through a
    voxel occupancy grid of the whole character (rest pose)."""
    T = np.array([(a, b, c) for _, _, a, b, c in triangles(geo)], dtype=np.int64)
    lo = V[used].min(0) - 0.04
    hi = V[used].max(0) + 0.04
    dims = np.ceil((hi - lo) / cell).astype(int) + 1
    occ = _grow(_voxelise(V, T, lo, dims, cell))
    P = V[used]
    Nn = N[used]
    up = np.where(np.abs(Nn[:, 2:3]) < 0.9, np.array([[0.0, 0.0, 1.0]]), np.array([[1.0, 0.0, 0.0]]))
    Tn = np.cross(up, Nn)
    Tn /= np.maximum(np.linalg.norm(Tn, axis=1, keepdims=True), 1e-12)
    Bn = np.cross(Nn, Tn)
    k = np.arange(ndir) + 0.5
    r = np.sqrt(k / ndir)
    ph = k * 2.399963229728653
    dl = np.stack([r * np.cos(ph), r * np.sin(ph), np.sqrt(np.maximum(0.0, 1.0 - r * r))], 1)
    D = (dl[None, :, 0:1] * Tn[:, None, :] + dl[None, :, 1:2] * Bn[:, None, :]
         + dl[None, :, 2:3] * Nn[:, None, :])
    org = P + Nn * (cell * 1.3)
    alive = np.ones((len(P), ndir), dtype=bool)
    hit = np.zeros_like(alive)
    dm = np.asarray(dims) - 1
    for sidx in range(1, steps + 1):
        q = org[:, None, :] + D * (step * sidx)
        i = np.floor((q - lo) / cell).astype(np.int64)
        ok = np.all((i >= 0) & (i <= dm[None, None, :]), axis=2)
        i = np.clip(i, 0, dm[None, None, :])
        h = occ[i[..., 0], i[..., 1], i[..., 2]] & ok
        hit |= h & alive
        alive &= ~h
    ao = np.ones(len(V), dtype=np.float64)
    ao[used] = 1.0 - hit.mean(1)
    return np.clip(ao ** 1.15, 0.0, 1.0)


def face_scales(geo, V):
    """Metres per unit s and per unit t for every face: {island: (n_faces, 2)}.

    Per-face scales keep painted patterns at a constant world size even where
    an island is stretched (dense face columns) or repacked into a cell."""
    out = {}
    for ii, isl in enumerate(geo.islands):
        u0, v0, u1, v1 = isl.uv_rect
        inv = np.array([[1.0 / (u1 - u0), 0.0], [0.0, 1.0 / (v1 - v0)]])
        res = np.ones((len(isl.faces), 2))
        for fi, (f, uv) in enumerate(zip(isl.faces, isl.uvs)):
            ns = nt = den = 0.0
            for k in range(1, len(f) - 1):
                a, b, c = f[0], f[k], f[k + 1]
                ua, ub, uc = uv[0], uv[k], uv[k + 1]
                dS = np.array([[ub[0] - ua[0], uc[0] - ua[0]], [ub[1] - ua[1], uc[1] - ua[1]]]) @ inv
                det = dS[0, 0] * dS[1, 1] - dS[0, 1] * dS[1, 0]
                if abs(det) < 1e-12:
                    continue
                dP = np.array([V[b] - V[a], V[c] - V[a]])
                J = dP.T @ np.linalg.inv(dS).T
                ar = abs(det) * 0.5
                ns += float(np.linalg.norm(J[:, 0])) * ar
                nt += float(np.linalg.norm(J[:, 1])) * ar
                den += ar
            if den > 0:
                res[fi] = (ns / den, nt / den)
        out[ii] = res
    return out


# ---------------------------------------------------------------------------
# rasterisation
# ---------------------------------------------------------------------------
def rasterize(geo, material, size, V, N, extra, face_attr=None):
    H = W = size
    A = np.concatenate([V, N, extra], axis=1).astype(np.float32)
    C = A.shape[1]
    K = 0 if not face_attr else next(iter(face_attr.values())).shape[1]
    cover = np.zeros((H, W), dtype=bool)
    isl_id = np.full((H, W), -1, dtype=np.int16)
    tag_id = np.full((H, W), -1, dtype=np.int16)
    st = np.zeros((H, W, 2), dtype=np.float32)
    attr = np.zeros((H, W, C + K), dtype=np.float32)
    tags = []
    bbox = {}
    for ii, isl in enumerate(geo.islands):
        if isl.material != material:
            continue
        u0, v0, u1, v1 = isl.uv_rect
        bb = [H, -1, W, -1]
        for fi, (f, uv) in enumerate(zip(isl.faces, isl.uvs)):
            tg = isl.tags[fi]
            if tg not in tags:
                tags.append(tg)
            ti = tags.index(tg)
            for k in range(1, len(f) - 1):
                ia, ib, ic = f[0], f[k], f[k + 1]
                ua, ub, uc = uv[0], uv[k], uv[k + 1]
                ax, ay = ua[0] * size, (1.0 - ua[1]) * size
                bx, by = ub[0] * size, (1.0 - ub[1]) * size
                cx, cy = uc[0] * size, (1.0 - uc[1]) * size
                x0 = max(int(math.floor(min(ax, bx, cx))), 0)
                x1 = min(int(math.ceil(max(ax, bx, cx))), W - 1)
                y0 = max(int(math.floor(min(ay, by, cy))), 0)
                y1 = min(int(math.ceil(max(ay, by, cy))), H - 1)
                den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
                if x1 < x0 or y1 < y0 or abs(den) < 1e-12:
                    continue
                xs = np.arange(x0, x1 + 1) + 0.5
                ys = np.arange(y0, y1 + 1) + 0.5
                X, Y = np.meshgrid(xs, ys)
                w0 = ((by - cy) * (X - cx) + (cx - bx) * (Y - cy)) / den
                w1 = ((cy - ay) * (X - cx) + (ax - cx) * (Y - cy)) / den
                w2 = 1.0 - w0 - w1
                inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
                if not inside.any():
                    continue
                yi, xi = np.nonzero(inside)
                w0, w1, w2 = w0[inside], w1[inside], w2[inside]
                sl = (slice(y0, y1 + 1), slice(x0, x1 + 1))
                st[sl][yi, xi, 0] = (w0 * ua[0] + w1 * ub[0] + w2 * uc[0] - u0) / (u1 - u0)
                st[sl][yi, xi, 1] = (w0 * ua[1] + w1 * ub[1] + w2 * uc[1] - v0) / (v1 - v0)
                attr[sl][yi, xi, :C] = (w0[:, None] * A[ia] + w1[:, None] * A[ib] + w2[:, None] * A[ic])
                if face_attr is not None:
                    attr[sl][yi, xi, C:] = face_attr[ii][fi]
                isl_id[sl][yi, xi] = ii
                tag_id[sl][yi, xi] = ti
                cover[sl][yi, xi] = True
                bb[0] = min(bb[0], y0)
                bb[1] = max(bb[1], y1)
                bb[2] = min(bb[2], x0)
                bb[3] = max(bb[3], x1)
        bbox[ii] = tuple(bb)
    return dict(size=size, cover=cover, isl=isl_id, tag=tag_id, tags=tags, st=st, attr=attr, bbox=bbox)


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def _noise(h, w, cy, cx, seed):
    rng = np.random.default_rng(seed)
    g = rng.random((max(2, int(cy)), max(2, int(cx))), dtype=np.float32)
    return np.asarray(Image.fromarray(g).resize((w, h), Image.BICUBIC), dtype=np.float32)


def fbm(h, w, cells, octaves=4, seed=0, gain=0.5, aspect=1.0):
    out = np.zeros((h, w), dtype=np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        c = cells * (2 ** o)
        out += amp * _noise(h, w, c * aspect, max(2.0, c / aspect), seed + 101 * o)
        tot += amp
        amp *= gain
    return out / tot


def _blur_island(vals, d, radius=6, passes=2):
    """Box-blur a per-texel value inside one island (normalised by coverage)."""
    y0, y1, x0, x1 = d["sl"][0].start, d["sl"][0].stop - 1, d["sl"][1].start, d["sl"][1].stop - 1
    h, w = y1 - y0 + 1, x1 - x0 + 1
    a = np.zeros((h, w), dtype=np.float32)
    a[d["m"]] = vals
    c0 = d["m"].astype(np.float32)
    k = 2 * radius + 1

    def box(x):
        # one pad for both axes; each axis pass returns the input extent
        p = np.pad(x, radius, mode="edge")
        c = np.cumsum(p, axis=0)
        c = np.concatenate([np.zeros((1, c.shape[1]), dtype=np.float32), c], 0)
        x = (c[k:] - c[:-k]) / k
        c = np.cumsum(x, axis=1)
        c = np.concatenate([np.zeros((c.shape[0], 1), dtype=np.float32), c], 1)
        return (c[:, k:] - c[:, :-k]) / k

    for _ in range(passes):
        a = box(a) / np.maximum(box(c0), 1e-4)
    assert a.shape == (h, w), (a.shape, h, w)
    return np.clip(a[d["m"]], 0.0, 1.0)


def _make_scalp(head_mod):
    """Soft hair-line mask for head texels: 1 under the hair cap, fading below it.

    The hair line comes from the head generator itself, so the painted shadow
    follows the cap edge instead of a voxel approximation of it.
    """
    prof = np.array(head_mod.HEAD_PROFILE, dtype=np.float64)
    pz = prof[:, 0]

    def scalp(P, noise=None):
        out = np.zeros(len(P), dtype=np.float32)
        sel = np.nonzero(P[:, 2] > 1.56)[0]
        if len(sel) == 0:
            return out
        x, y, z = P[sel, 0], P[sel, 1], P[sel, 2]
        cy = np.interp(z, pz, prof[:, 1])
        a = np.interp(z, pz, prof[:, 2])
        b = np.where(y < cy, np.interp(z, pz, prof[:, 3]), np.interp(z, pz, prof[:, 4]))
        p = 2.0 / np.interp(z, pz, prof[:, 5])
        sx = np.sign(x) * np.abs(x / a) ** (1.0 / p)
        sy = np.sign(cy - y) * np.abs((cy - y) / b) ** (1.0 / p)
        th = np.degrees(np.arctan2(sx, sy))
        zh = np.array([head_mod.hairline(float(t)) for t in th], dtype=np.float32)
        n = (noise[sel] - 0.5) * 0.0016 if noise is not None else 0.0
        out[sel] = sstep(zh - 0.026 + n, zh + 0.004 + n, z)
        return out
    return scalp


def mix(col, target, t):
    tg = np.asarray(target, dtype=np.float32)
    if tg.ndim == 1:
        tg = tg[None, :]
    return col + (tg - col) * t[:, None]


def line(p, period, width, phase=0.0):
    """1 inside a band of +-width/2 around p = (k + phase) * period."""
    d = np.abs(((p / period - phase + 0.5) % 1.0) - 0.5) * period
    return 1.0 - sstep(0.5 * width, width, d)


def dilate_fill(img, cover, iters=8):
    """Grow covered texels into the gutters so mip-maps do not bleed."""
    img = np.array(img, dtype=np.float32, copy=True)
    mask = cover.copy()
    squeeze = img.ndim == 2
    if squeeze:
        img = img[..., None]
    for _ in range(iters):
        acc = np.zeros_like(img)
        cnt = np.zeros(mask.shape, dtype=np.float32)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            sm = np.roll(mask, (dy, dx), (0, 1))
            acc += np.roll(img, (dy, dx), (0, 1)) * sm[..., None]
            cnt += sm
        new = (~mask) & (cnt > 0)
        if not new.any():
            break
        img[new] = acc[new] / cnt[new][:, None]
        mask |= new
    return img[..., 0] if squeeze else img


def height_to_normal(hmap, wx, wy, strength=1.0):
    """Tangent-space normal (OpenGL, +Y = +V) from a height field in metres.

    wx / wy are the world size of one texel along +U / +V."""
    gx = np.zeros_like(hmap)
    gy = np.zeros_like(hmap)
    gx[:, 1:-1] = (hmap[:, 2:] - hmap[:, :-2]) * 0.5
    gy[1:-1, :] = (hmap[2:, :] - hmap[:-2, :]) * 0.5
    nx = -gx / wx * strength
    ny = gy / wy * strength
    nz = np.ones_like(hmap)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.stack([nx / ln, ny / ln, nz / ln], -1)


class Painter:
    """Per-atlas scratch space; the paint_* methods fill the maps in place."""

    def __init__(self, geo, material, size, V, N, ao, curv, scales):
        self.geo = geo
        self.material = material
        self.size = size
        extra = np.concatenate([ao[:, None], curv[:, None],
                                np.array([[p.get(k, 0.0) for k in PAINT] for p in geo.paints],
                                         dtype=np.float64)], axis=1)
        self.R = rasterize(geo, material, size, V, N, extra, face_attr=scales)
        H = W = size
        self.bc = np.zeros((H, W, 3), dtype=np.float32)
        self.rough = np.full((H, W), 0.6, dtype=np.float32)
        self.metal = np.zeros((H, W), dtype=np.float32)
        self.emis = np.zeros((H, W), dtype=np.float32)
        self.height = np.zeros((H, W), dtype=np.float32)
        self.fscale = self.R["attr"][..., -2:]
        self.wx = np.full((H, W), 1e-3, dtype=np.float32)
        self.wy = np.full((H, W), 1e-3, dtype=np.float32)
        self.ao = self.R["attr"][..., 6]
        self.curv = self.R["attr"][..., 7]
        self.paint = {k: self.R["attr"][..., 8 + i] for i, k in enumerate(PAINT)}
        self.n_lo = fbm(H, W, 5, 4, 11)
        self.n_mid = fbm(H, W, 36, 3, 12)
        self.n_hi = fbm(H, W, 260, 2, 13)
        self.n_strand = _noise(H, W, 10, 420, 14)
        self.n_strand_h = _noise(H, W, 620, 14, 16)
        self.n_pore = _noise(H, W, 900, 900, 17)
        self.n_brush = _noise(H, W, 240, 10, 15)

    # -- island access ------------------------------------------------------
    def islands(self):
        for ii, isl in enumerate(self.geo.islands):
            if isl.material == self.material and ii in self.R["bbox"]:
                yield ii, isl

    def view(self, ii):
        y0, y1, x0, x1 = self.R["bbox"][ii]
        sl = (slice(y0, y1 + 1), slice(x0, x1 + 1))
        m = self.R["isl"][sl] == ii
        d = dict(m=m, sl=sl)
        d["s"] = self.R["st"][sl][..., 0][m]
        d["t"] = self.R["st"][sl][..., 1][m]
        d["P"] = self.R["attr"][sl][..., 0:3][m]
        d["N"] = self.R["attr"][sl][..., 3:6][m]
        d["ao"] = self.R["attr"][sl][..., 6][m]
        d["curv"] = self.R["attr"][sl][..., 7][m]
        d["tag"] = self.R["tag"][sl][m]
        for k in PAINT:
            d[k] = self.R["attr"][sl][..., 8 + PAINT.index(k)][m]
        d["lo"] = self.n_lo[sl][m]
        d["mid"] = self.n_mid[sl][m]
        d["hi"] = self.n_hi[sl][m]
        d["strand"] = self.n_strand[sl][m]
        d["strand_h"] = self.n_strand_h[sl][m]
        d["pore"] = self.n_pore[sl][m]
        d["brush"] = self.n_brush[sl][m]
        u0, v0, u1, v1 = self.geo.islands[ii].uv_rect
        fs = self.fscale[sl][..., 0][m]
        ft = self.fscale[sl][..., 1][m]
        d["pu"] = d["s"] * fs                      # world-space pattern coordinates (m)
        d["pv"] = d["t"] * ft
        # world size of one texel along +U / +V: metres per unit s divided by texels per unit s
        self.wx[sl][m] = fs / ((u1 - u0) * self.size)
        self.wy[sl][m] = ft / ((v1 - v0) * self.size)
        return d

    def store(self, d, col=None, rough=None, metal=None, emis=None, height=None):
        sl, m = d["sl"], d["m"]
        if col is not None:
            self.bc[sl][m] = col
        if rough is not None:
            self.rough[sl][m] = rough
        if metal is not None:
            self.metal[sl][m] = metal
        if emis is not None:
            self.emis[sl][m] = emis
        if height is not None:
            self.height[sl][m] = height

    def tag_mask(self, d, name):
        if name not in self.R["tags"]:
            return np.zeros(len(d["s"]), dtype=bool)
        return d["tag"] == self.R["tags"].index(name)


# ---------------------------------------------------------------------------
# Suit
# ---------------------------------------------------------------------------
def paint_suit(pt):
    base = np.array([0.095, 0.105, 0.130], dtype=np.float32)
    for ii, isl in pt.islands():
        d = pt.view(ii)
        pu, pv = d["pu"], d["pv"]
        kind = isl.paint or isl.name
        col = base[None, :] * (0.80 + 0.40 * d["lo"])[:, None]
        gx = np.abs(((pu / 0.014) % 1.0) - 0.5)
        gy = np.abs(((pv / 0.014) % 1.0) - 0.5)
        rip = np.maximum(sstep(0.43, 0.49, gx), sstep(0.43, 0.49, gy))
        weave = np.sin(pu * 2 * PI / 0.0035) * np.sin(pv * 2 * PI / 0.0035)
        col *= (1.0 + 0.10 * rip + 0.05 * weave)[:, None]
        rough = 0.64 + 0.10 * (d["mid"] - 0.5) - 0.05 * rip
        height = 0.00012 * weave + 0.00008 * rip
        emis = np.zeros(len(pu), dtype=np.float32)
        P, N = d["P"], d["N"]
        side = np.where(P[:, 0] >= 0.0, 1.0, -1.0)
        Pm = P * np.stack([side, np.ones_like(side), np.ones_like(side)], 1)
        Nm = N * np.stack([side, np.ones_like(side), np.ones_like(side)], 1)

        def seam(dist, width=0.0016):
            return 1.0 - sstep(width * 0.5, width, np.abs(dist))

        if kind in ("torso",):
            z = P[:, 2]
            sm = np.maximum.reduce([seam(z - 1.035), seam(z - 1.190), seam(z - 1.335)])
            ang = np.arctan2(N[:, 1], N[:, 0])
            sm = np.maximum(sm, np.maximum(seam(ang, 0.035), seam(np.abs(ang) - PI, 0.035)))
            waist = 1.0 - sstep(0.045, 0.060, np.abs(z - 1.085))
            rib = 0.5 + 0.5 * np.sin(z * 2 * PI / 0.0085)
            chest = sstep(1.335, 1.345, z) * (1.0 - sstep(1.44, 1.46, z))
            col = mix(col, col * 1.25, chest * 0.6)
            col *= (1.0 - 0.55 * sm)[:, None]
            col = mix(col, col * 0.72, waist * (1.0 - rib))
            height += -0.0006 * sm + 0.0005 * waist * rib
            rough += 0.06 * waist
            spine = (np.abs(P[:, 0]) < 0.010) & (P[:, 1] > 0.02)
            col[spine] *= 0.6
        elif kind in ("leg",):
            z = P[:, 2]
            sm = np.maximum(seam(z - 0.800), seam(z - 0.360))
            ang = np.arctan2(Nm[:, 1], Nm[:, 0])
            outer = seam(ang, 0.030)
            inner = seam(np.abs(ang) - PI, 0.030)
            sm = np.maximum(sm, inner)
            knee = 1.0 - sstep(0.070, 0.085, np.abs(z - S.KNEE[2]))
            rib = 0.5 + 0.5 * np.sin(z * 2 * PI / 0.0085)
            col *= (1.0 - 0.55 * sm)[:, None]
            col = mix(col, col * 0.72, knee * (1.0 - rib))
            height += -0.0006 * sm + 0.0005 * knee * rib
            rough += 0.06 * knee
            col = mix(col, np.array([0.35, 0.38, 0.42]), outer * 0.9)
            rough = rough * (1.0 - 0.4 * outer)
            emis = np.maximum(emis, 0.85 * outer)
            height += 0.0004 * outer
        elif kind in ("arm",):
            ax = np.array(S.ARM_DIR)
            dist = (Pm - np.array(S.ELBOW)) @ ax
            sm = np.maximum(seam(dist - 0.125), seam(dist + 0.105))
            dors = np.array(S.DORSAL_R) * np.array([-1.0, 1.0, 1.0])
            ang = np.arctan2(Nm @ dors, Nm[:, 1])
            outer = seam(ang - 0.5 * PI, 0.032)
            sm = np.maximum(sm, seam(ang + 0.5 * PI, 0.032))
            elbow = 1.0 - sstep(0.055, 0.070, np.abs(dist))
            rib = 0.5 + 0.5 * np.sin(dist * 2 * PI / 0.0085)
            col *= (1.0 - 0.55 * sm)[:, None]
            col = mix(col, col * 0.72, elbow * (1.0 - rib))
            height += -0.0006 * sm + 0.0005 * elbow * rib
            rough += 0.06 * elbow
            col = mix(col, np.array([0.35, 0.38, 0.42]), outer * 0.9)
            rough = rough * (1.0 - 0.4 * outer)
            emis = np.maximum(emis, 0.85 * outer)
            height += 0.0004 * outer
        elif kind in ("boot",):
            z = P[:, 2]
            col = mix(col, np.array([0.045, 0.048, 0.055]), np.full(len(z), 0.75))
            rough = rough - 0.14
            strap = np.maximum(seam(z - 0.175, 0.011), seam(z - 0.115, 0.011))
            col = mix(col, np.array([0.13, 0.14, 0.16]), strap * 0.9)
            height += 0.0008 * strap
            rough = rough + 0.05 * strap
        if pt.tag_mask(d, "strap").any():
            diag = np.sin((pu + pv) * 2 * PI / 0.004)
            col = mix(col, np.array([0.115, 0.12, 0.13]) * (1.0 + 0.12 * diag)[:, None], np.full(len(pu), 0.85))
            rough = rough + 0.08
            height += 0.00015 * diag
        if pt.tag_mask(d, "cable").any():
            ring = 0.5 + 0.5 * np.sin(pv * 2 * PI / 0.006)
            col = mix(col, np.array([0.04, 0.042, 0.048]) * (0.85 + 0.3 * ring)[:, None], np.full(len(pu), 0.9))
            rough = rough - 0.1
            height += 0.0004 * ring
        pt.store(d, col=np.clip(col, 0, 1), rough=np.clip(rough, 0.05, 1), emis=emis, height=height)


# ---------------------------------------------------------------------------
# Skin
# ---------------------------------------------------------------------------
def _brow_alpha(P, mask, streak):
    """Eyebrow coverage: a tapered, arched band of slanted hairs.

    The vertex paint only marks where the brow sits; the shape itself is
    evaluated per texel from the head-space position so the band has a clean
    arch, a thick inner end and a pointed tail instead of a blurred blob.
    """
    w = np.clip(mask, 0.0, 1.0)
    sw = float(w.sum())
    if sw < 1.0:
        return np.zeros(len(P), dtype=np.float32)
    ax = np.abs(P[:, 0])
    z = P[:, 2]
    z0 = float((z * w).sum() / sw) - 0.0012
    u = (ax - 0.0105) / 0.0500
    uc = np.clip(u, 0.0, 1.0)
    rise = 1.0 - (1.0 - np.minimum(uc / 0.62, 1.0)) ** 2
    fall = np.maximum(0.0, (uc - 0.62) / 0.38) ** 1.5
    zc = z0 + 0.0046 * rise - 0.0052 * fall
    half = 0.0041 * (1.0 - 0.50 * uc) * (1.0 - 0.86 * sstep(0.66, 1.0, uc)) * sstep(-0.05, 0.12, u)
    v = (z - zc) / np.maximum(half, 1e-5)
    core = 1.0 - sstep(0.50, 1.05, np.abs(v))
    phi = np.radians(62.0 - 46.0 * uc)                 # hairs lie flatter toward the tail
    q = (-ax * np.sin(phi) + (z - zc) * np.cos(phi)) / 0.00085
    n = len(streak)
    fi = (q - np.floor(q)) * n
    i0 = np.floor(fi).astype(np.int64) % n
    fr = (fi - np.floor(fi)).astype(np.float32)
    st = streak[i0] * (1.0 - fr) + streak[(i0 + 1) % n] * fr
    gate = sstep(0.02, 0.20, w) * (1.0 - sstep(0.92, 1.02, u))
    alpha = core * (0.52 + 0.48 * sstep(0.22, 0.78, st)) * gate
    shade = 0.22 * np.exp(-(v * 0.55) ** 2) * gate      # soft shadow that grounds the band
    return np.clip(np.maximum(alpha, shade), 0.0, 1.0).astype(np.float32)


def paint_skin(pt, scalp):
    base = np.array([0.58, 0.36, 0.27], dtype=np.float32)
    hair_shade = np.array([0.055, 0.040, 0.036], dtype=np.float32)
    streak = np.random.default_rng(31).random(1024).astype(np.float32)
    for ii, isl in pt.islands():
        d = pt.view(ii)
        P, N = d["P"], d["N"]
        col = base[None, :] * (0.96 + 0.07 * d["lo"])[:, None]
        col += (d["mid"] - 0.5)[:, None] * np.array([0.022, 0.015, 0.014], dtype=np.float32)[None, :]
        col *= (1.0 + 0.05 * (d["pore"] - 0.5))[:, None]
        rough = 0.52 + 0.08 * (d["hi"] - 0.5)
        height = (d["hi"] - 0.5) * 0.000035 + (d["pore"] - 0.5) * 0.00002
        col = mix(col, np.array([0.62, 0.22, 0.18]), 0.42 * np.clip(d["blush"], 0, 1))
        col = mix(col, np.array([0.20, 0.11, 0.11]), 0.34 * np.clip(d["makeup"], 0, 1))
        brow = _brow_alpha(P, d["brow"], streak)
        col = mix(col, np.array([0.030, 0.022, 0.020]), 0.90 * brow)
        rough = rough + 0.12 * brow
        height = height + 0.00004 * brow
        col = mix(col, np.array([0.015, 0.013, 0.013]), 0.94 * np.clip(d["lash"], 0, 1))
        lip = sstep(0.08, 0.55, d["lip"])
        col = mix(col, np.array([0.40, 0.165, 0.155]), 0.88 * lip)
        rough = rough - 0.20 * lip
        lines = np.sin(d["pu"] * 2 * PI / 0.0016) * lip
        height += 0.00005 * lines
        col = mix(col, np.array([0.10, 0.045, 0.04]), 0.8 * np.clip(d["nostril"], 0, 1))
        col = mix(col, np.array([0.18, 0.045, 0.05]), np.clip(d["mouth"], 0, 1))
        rough = rough + 0.1 * np.clip(d["mouth"], 0, 1)
        nail = sstep(0.30, 0.70, d["nail"])
        col = mix(col, np.array([0.62, 0.42, 0.40]), nail)
        rough = rough - 0.30 * nail
        height += 0.0002 * nail
        if scalp is not None and isl.paint == "face":
            sc = scalp(P, d["hi"])
            col = mix(col, hair_shade, 0.70 * sc)
            rough = rough + 0.15 * sc
        if isl.paint == "ear":
            col = mix(col, np.array([0.62, 0.28, 0.24]), np.full(len(col), 0.25))
        pt.store(d, col=np.clip(col, 0, 1), rough=np.clip(rough, 0.12, 1), height=height)


# ---------------------------------------------------------------------------
# Hair
# ---------------------------------------------------------------------------
def paint_hair(pt):
    for ii, isl in pt.islands():
        d = pt.view(ii)
        st = d["strand"]
        fine = np.sin(d["pu"] * 2 * PI / 0.0011 + 6.0 * st)
        col = np.array([0.020, 0.019, 0.025], dtype=np.float32)[None, :] * (0.55 + 0.9 * st)[:, None]
        col *= (0.90 + 0.10 * fine)[:, None]
        tip = sstep(0.35, 1.0, d["t"])
        col = mix(col, col * 1.5 + np.array([0.006, 0.020, 0.026], dtype=np.float32), tip * 0.6)
        hi = sstep(0.82, 0.96, st)
        col = mix(col, np.array([0.045, 0.10, 0.13]), hi * 0.5)
        rough = 0.56 + 0.12 * (st - 0.5)
        height = 0.00025 * st + 0.00008 * fine
        pt.store(d, col=np.clip(col, 0, 1), rough=np.clip(rough, 0.2, 1), height=height)


# ---------------------------------------------------------------------------
# Eyes / mouth
# ---------------------------------------------------------------------------
def paint_eyes(pt, eye_uv):
    for ii, isl in pt.islands():
        d = pt.view(ii)
        n = len(d["s"])
        if isl.name == "eyeball":
            cu, cv = eye_uv["iris_center_uv"]
            r = np.hypot(d["s"] - cu, d["t"] - cv)
            ang = np.arctan2(d["t"] - cv, d["s"] - cu)
            ir = eye_uv["iris_radius_uv"]
            pr = eye_uv["pupil_radius_uv"]
            sclera = np.array([0.70, 0.68, 0.66], dtype=np.float32)[None, :] * (0.96 + 0.06 * d["mid"])[:, None]
            sclera = mix(sclera, np.array([0.60, 0.36, 0.33]), sstep(0.30, 0.50, r) * 0.7)
            fib = 0.5 + 0.5 * np.sin(ang * 46.0 + 9.0 * d["mid"])
            iris = mix(np.tile(np.array([0.16, 0.42, 0.46], dtype=np.float32), (n, 1)),
                       np.array([0.45, 0.74, 0.76]), fib * (1.0 - sstep(ir * 0.55, ir, r)) * 0.8)
            iris = mix(iris, np.array([0.03, 0.05, 0.06]), sstep(ir * 0.86, ir, r))
            col = mix(sclera, iris, 1.0 - sstep(ir * 0.97, ir * 1.03, r))
            col = mix(col, np.array([0.01, 0.01, 0.012]), 1.0 - sstep(pr * 0.92, pr * 1.05, r))
            rough = 0.16 + 0.05 * d["mid"]
            emis = 0.45 * (1.0 - sstep(0.012, 0.022, np.abs(r - ir * 0.80)))
            pt.store(d, col=np.clip(col, 0, 1), rough=rough, emis=emis, height=np.zeros(n, dtype=np.float32))
        elif isl.name.startswith("teeth"):
            gap = line(d["s"], 0.1, 0.012)
            col = np.tile(np.array([0.62, 0.58, 0.50], dtype=np.float32), (n, 1)) * (1.0 - 0.45 * gap)[:, None]
            col *= (0.92 + 0.10 * d["lo"])[:, None]
            pt.store(d, col=col, rough=0.28 + 0.1 * gap, height=-0.0004 * gap)
        elif isl.name == "tongue":
            col = np.tile(np.array([0.42, 0.14, 0.16], dtype=np.float32), (n, 1)) * (0.9 + 0.2 * d["lo"])[:, None]
            pt.store(d, col=col, rough=0.42, height=np.zeros(n, dtype=np.float32))
        else:  # mouth_in
            col = np.tile(np.array([0.16, 0.04, 0.05], dtype=np.float32), (n, 1)) * (0.8 + 0.4 * d["lo"])[:, None]
            pt.store(d, col=np.clip(col, 0, 1), rough=0.55, height=np.zeros(n, dtype=np.float32))


# ---------------------------------------------------------------------------
# Armor / hard surface
# ---------------------------------------------------------------------------
ARMOR_BASE = {
    "armor": ((0.185, 0.205, 0.235), 0.85, 0.40),
    "armor_dark": ((0.050, 0.055, 0.065), 0.15, 0.62),
    "metal": ((0.520, 0.540, 0.570), 1.00, 0.30),
    "glass": ((0.020, 0.030, 0.045), 0.00, 0.08),
    "accent": ((0.520, 0.550, 0.580), 0.30, 0.42),
    "rubber": ((0.030, 0.030, 0.035), 0.00, 0.85),
    "blade": ((0.640, 0.670, 0.700), 1.00, 0.16),
    "strap": ((0.110, 0.115, 0.125), 0.00, 0.72),
    "cable": ((0.040, 0.042, 0.048), 0.00, 0.55),
}

#: (island, s0, s1, t0, t1, colour) painted stencil marks in island space
DECALS = [
    ("chest_plate", 0.10, 0.34, 0.60, 0.655, (0.55, 0.58, 0.62)),
    ("chest_plate", 0.10, 0.16, 0.50, 0.585, (0.55, 0.58, 0.62)),
    ("back_unit", 0.14, 0.40, 0.12, 0.16, (0.52, 0.55, 0.59)),
    ("pauldron_l", 0.20, 0.60, 0.80, 0.86, (0.54, 0.57, 0.61)),
    ("cyber_forearm", 0.08, 0.30, 0.10, 0.14, (0.54, 0.57, 0.61)),
    ("shin_guard_l", 0.30, 0.70, 0.06, 0.10, (0.52, 0.55, 0.59)),
]


def paint_armor(pt):
    for ii, isl in pt.islands():
        d = pt.view(ii)
        n = len(d["s"])
        pu, pv = d["pu"], d["pv"]
        hsh = (sum(ord(c) for c in isl.name) * 37) % 17 / 17.0
        col = np.zeros((n, 3), dtype=np.float32)
        rough = np.zeros(n, dtype=np.float32)
        metal = np.zeros(n, dtype=np.float32)
        emis = np.clip(d["emis"], 0.0, 1.0).astype(np.float32)
        height = np.zeros(n, dtype=np.float32)
        wear = sstep(0.22, 0.55, d["curv"]) * (0.45 + 0.55 * d["mid"])
        cav = sstep(0.12, 0.45, -d["curv"])
        for tag, (b, mt, rg) in ARMOR_BASE.items():
            m = pt.tag_mask(d, tag)
            if not m.any():
                continue
            c = np.tile(np.array(b, dtype=np.float32), (int(m.sum()), 1))
            r = np.full(int(m.sum()), rg, dtype=np.float32)
            me = np.full(int(m.sum()), mt, dtype=np.float32)
            hh = np.zeros(int(m.sum()), dtype=np.float32)
            w = wear[m]
            cv = cav[m]
            if tag == "armor":
                c *= (0.86 + 0.28 * hsh) * (0.92 + 0.16 * d["lo"][m])[:, None]
                grooves = np.maximum(line(pv[m], 0.055, 0.0018, 0.35 + 0.4 * hsh),
                                     line(pu[m], 0.085, 0.0018, 0.2 + 0.5 * hsh))
                c *= (1.0 - 0.6 * grooves)[:, None]
                hh += -0.0006 * grooves
                c = mix(c, np.array([0.50, 0.52, 0.55]), w * 0.85)
                r = r - 0.14 * w + 0.12 * (d["hi"][m] - 0.5)
                me = np.clip(me + 0.15 * w, 0, 1)
                c *= (1.0 - 0.45 * cv)[:, None]
                r = r + 0.22 * cv
                hh += 0.00010 * (d["hi"][m] - 0.5)
            elif tag == "armor_dark":
                c *= (0.9 + 0.2 * d["lo"][m])[:, None]
                r = r + 0.10 * (d["hi"][m] - 0.5)
                c = mix(c, np.array([0.16, 0.17, 0.19]), w * 0.5)
            elif tag == "metal":
                br = d["brush"][m]
                c *= (0.88 + 0.24 * br)[:, None]
                r = r + 0.12 * (br - 0.5) - 0.08 * w
                c *= (1.0 - 0.4 * cv)[:, None]
                hh += 0.00006 * (br - 0.5)
            elif tag == "glass":
                c *= (0.8 + 0.4 * d["lo"][m])[:, None]
                r = r + 0.04 * (d["hi"][m] - 0.5)
            elif tag == "accent":
                c *= (0.92 + 0.16 * d["lo"][m])[:, None]
                emis[m] = np.maximum(emis[m], 0.35 + 0.45 * np.clip(d["accent"][m], 0, 1))
            elif tag == "rubber":
                tread = np.sin(pu[m] * 2 * PI / 0.012) * np.sin(pv[m] * 2 * PI / 0.012)
                c *= (0.9 + 0.2 * tread)[:, None]
                hh += 0.0008 * tread
            elif tag == "blade":
                edge = sstep(0.25, 0.6, d["curv"][m])
                c = mix(c, np.array([0.90, 0.93, 0.96]), edge * 0.8)
                r = r - 0.06 * edge
                emis[m] = np.maximum(emis[m], 0.55 * edge)
            col[m], rough[m], metal[m], height[m] = c, r, me, hh
        c0, c1, c2, c3 = getattr(isl, "main_cell", (0.0, 0.0, 1.0, 1.0))
        for name, s0, s1, t0, t1, dc in DECALS:
            if name != isl.name:
                continue
            S0, S1 = c0 + s0 * (c2 - c0), c0 + s1 * (c2 - c0)
            T0, T1 = c1 + t0 * (c3 - c1), c1 + t1 * (c3 - c1)
            dm = (d["s"] > S0) & (d["s"] < S1) & (d["t"] > T0) & (d["t"] < T1) & pt.tag_mask(d, "armor")
            if dm.any():
                col[dm] = mix(col[dm], np.array(dc, dtype=np.float32), 0.85 * (0.6 + 0.4 * d["hi"][dm]))
                rough[dm] = 0.5
        pt.store(d, col=np.clip(col, 0, 1), rough=np.clip(rough, 0.04, 1), metal=np.clip(metal, 0, 1),
                 emis=emis, height=height)


# ---------------------------------------------------------------------------
# team glyphs
# ---------------------------------------------------------------------------
def icon_chevron(n=256):
    y, x = np.mgrid[0:n, 0:n] / (n - 1.0)
    u = (x - 0.5) * 2.0
    v = (y - 0.5) * 2.0
    d1 = np.abs(v - np.abs(u) + 0.18)
    d2 = np.abs(v - np.abs(u) - 0.22)
    band = 1.0 - sstep(0.60, 0.66, np.abs(u))
    g = np.maximum(1.0 - sstep(0.07, 0.11, d1), 1.0 - sstep(0.07, 0.11, d2)) * band
    return np.clip(g, 0, 1)


def icon_hex(n=256):
    y, x = np.mgrid[0:n, 0:n] / (n - 1.0)
    u = (x - 0.5) * 2.0
    v = (y - 0.5) * 2.0
    h = np.maximum(np.abs(u) * 0.8660254 + np.abs(v) * 0.5, np.abs(v))
    ring = 1.0 - sstep(0.05, 0.09, np.abs(h - 0.66))
    core = 1.0 - sstep(0.26, 0.30, h)
    return np.clip(np.maximum(ring, core), 0, 1)


# ---------------------------------------------------------------------------
# driver
# ---------------------------------------------------------------------------
def _save(path, arr, srgb):
    a = np.clip(arr, 0.0, 1.0)
    if srgb:
        a = np.where(a <= 0.0031308, a * 12.92, 1.055 * np.power(a, 1.0 / 2.4) - 0.055)
    im = Image.fromarray((a * 255.0 + 0.5).astype(np.uint8))
    im.save(path, optimize=True)
    return os.path.getsize(path)


def paint_material(geo, material, size, V, N, ao, curv, scales, scalp=None, eye_uv=None):
    pt = Painter(geo, material, size, V, N, ao, curv, scales)
    if material == "Suit":
        paint_suit(pt)
    elif material == "Skin":
        paint_skin(pt, scalp)
    elif material == "Hair":
        paint_hair(pt)
    elif material == "Eyes":
        paint_eyes(pt, eye_uv)
    elif material == "Armor":
        paint_armor(pt)
    cover = pt.R["cover"]
    ao_map = np.clip(pt.ao, 0.0, 1.0)
    if material == "Skin":
        # the eye sockets, nostrils and lip line are small folds: a floor keeps the face
        # readable and stops the lid shells from popping out of a black socket
        ao_map = 0.45 + 0.55 * ao_map
    bc = pt.bc * (0.72 + 0.28 * ao_map)[..., None]
    orm = np.stack([ao_map, np.clip(pt.rough, 0.04, 1.0), np.clip(pt.metal, 0.0, 1.0)], -1)
    hmap = dilate_fill(pt.height, cover, 6)
    # 5e-5 m (0.05 mm) is about the finest texel of any island; denser texels (the lid shells)
    # would otherwise turn the texel-space skin noise into far steeper slopes than the face has
    nrm = height_to_normal(hmap, np.maximum(pt.wx, 5e-5), np.maximum(pt.wy, 5e-5), 1.0)
    nrm = dilate_fill(nrm, cover, 6)
    flat = ~cover
    nrm[flat] = (0.0, 0.0, 1.0)
    nrm = nrm * 0.5 + 0.5                          # normal map encoding: (0.5, 0.5, 1.0) is flat
    bc = dilate_fill(bc, cover, 6)
    orm = dilate_fill(orm, cover, 6)
    emis = dilate_fill(pt.emis, cover, 6)
    bc[flat] = bc[cover].mean(0)
    orm[flat] = orm[cover].mean(0)
    emis[flat] = 0.0
    return dict(bc=bc, orm=orm, n=nrm, e=emis, cover=cover)


def _bpp(kind):
    """Bytes per texel of the compressed format Unreal picks."""
    return {"BC": 0.5, "ORM": 1.0, "N": 1.0, "E": 0.5}[kind]


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)

    def arg(name, default=None):
        return argv[argv.index(name) + 1] if name in argv else default

    out = arg("--out", os.path.join(HERE, "..", "textures"))
    export = arg("--export")
    report = arg("--report")
    preview = arg("--preview")
    only = arg("--only")
    size_override = arg("--size")
    os.makedirs(out, exist_ok=True)
    t0 = time.time()
    geo = build_geo(1.0)
    V = np.asarray(geo.verts, dtype=np.float64)
    used = np.zeros(len(V), dtype=bool)
    for isl in geo.islands:
        for f in isl.faces:
            used[list(f)] = True
    N = vertex_normals(geo, V)
    curv = vertex_curvature(geo, V, N)
    ao = vertex_ao(geo, V, N, used)
    scales = face_scales(geo, V)
    print("geometry: %d verts, %d used, ao %.2f..%.2f (%.1fs)"
          % (len(V), int(used.sum()), ao[used].min(), ao[used].max(), time.time() - t0))

    # scalp mask: head texels that sit under the hair cap
    scalp = None
    try:
        import head as head_mod
        eye_uv = head_mod.EYE_UV
        scalp = _make_scalp(head_mod)
    except Exception:
        eye_uv = dict(iris_center_uv=(0.5, 0.5), iris_radius_uv=0.25, pupil_radius_uv=0.09)

    mats = [m for m in MATERIALS if not only or m in only.split(",")]
    rep = {"schema": "morphrig.textures/1", "maps": [], "convention": {
        "BC": "sRGB base colour", "ORM": "R=ambient occlusion, G=roughness, B=metallic (linear)",
        "N": "tangent space, OpenGL (+Y = +V); flip green on Unreal import",
        "E": "emissive mask (linear), multiplied by the team accent colour"}}
    total = 0.0
    for mat in mats:
        size = int(size_override) if size_override else SIZES[mat]
        t1 = time.time()
        res = paint_material(geo, mat, size, V, N, ao, curv, scales, scalp, eye_uv)
        for kind, key, srgb in (("BC", "bc", True), ("ORM", "orm", False), ("N", "n", False), ("E", "e", False)):
            path = os.path.join(out, "T_%s_%s.png" % (mat, kind))
            nbytes = _save(path, res[key], srgb)
            mem = size * size * _bpp(kind) * 4.0 / 3.0
            total += mem
            rep["maps"].append(dict(file=os.path.relpath(path, os.path.join(HERE, "..", "..")),
                                    material=mat, map=kind, size=size, png_bytes=nbytes,
                                    compressed_bytes_est=int(mem)))
        cov = float(res["cover"].mean())
        rep["maps"][-4]["uv_coverage"] = round(cov, 4)
        print("%-6s %4d px  coverage %.1f%%  %.1fs" % (mat, size, cov * 100.0, time.time() - t1))
        if preview:
            os.makedirs(preview, exist_ok=True)
            for key in ("bc", "orm", "n", "e"):
                im = Image.fromarray((np.clip(res[key], 0, 1) * 255).astype(np.uint8))
                im.resize((512, 512), Image.LANCZOS).save(os.path.join(preview, "tex_%s_%s.png" % (mat, key)))
    for name, fn in (("T_Accent_Icon.png", icon_chevron), ("T_Accent_Icon_B.png", icon_hex)):
        g = fn(256)
        path = os.path.join(out, name)
        _save(path, np.stack([g, g, g], -1), False)
        rep["maps"].append(dict(file=os.path.relpath(path, os.path.join(HERE, "..", "..")),
                                material="Team", map="Icon", size=256, png_bytes=os.path.getsize(path),
                                compressed_bytes_est=int(256 * 256 * 0.5 * 4 / 3)))
    rep["texture_memory_estimate_bytes"] = int(total)
    rep["texture_memory_estimate_mb"] = round(total / (1024.0 * 1024.0), 2)
    if report:
        with open(report, "w") as fh:
            json.dump(rep, fh, indent=1)
    if export:
        os.makedirs(export, exist_ok=True)
        for m in rep["maps"]:
            src = os.path.join(HERE, "..", "..", m["file"])
            dst = os.path.join(export, os.path.basename(src))
            if os.path.abspath(src) != os.path.abspath(dst):
                with open(src, "rb") as a, open(dst, "wb") as b:
                    b.write(a.read())
    print("texture memory estimate %.1f MB compressed, %.1fs total"
          % (total / (1024.0 * 1024.0), time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
