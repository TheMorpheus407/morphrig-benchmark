"""Procedural texture baking in UV space.

Every LOD0 triangle is rasterised into its material atlas; colour, roughness, metalness and a height
field are then evaluated as functions of the 3D surface position (and UV region), and the height field
is converted into a tangent space normal map. Maps are written as PNG (normal maps use the OpenGL
+Y convention; the Unreal import flips the green channel)."""
import math
import os
import numpy as np
from mathutils import Vector

from mg_params import J, MAT, MATERIALS, TEXSIZE, PAL, TEAM, hand_frame, FINGERS, THUMB_RADIUS
from mg_skeleton import finger_chain, mx
import mg_head
import mg_hair
import mg_gear


# ---------------------------------------------------------------- noise
_TABLE = np.random.default_rng(1234).random(1 << 16, dtype=np.float32)
_MASK = (1 << 16) - 1


def vnoise(x, y, z, seed=0):
    x = np.asarray(x, np.float32)
    y = np.asarray(y, np.float32)
    z = np.asarray(z, np.float32)
    fx0, fy0, fz0 = np.floor(x), np.floor(y), np.floor(z)
    ix, iy, iz = fx0.astype(np.int32), fy0.astype(np.int32), fz0.astype(np.int32)
    fx, fy, fz = x - fx0, y - fy0, z - fz0
    fx *= fx * (3 - 2 * fx)
    fy *= fy * (3 - 2 * fy)
    fz *= fz * (3 - 2 * fz)
    with np.errstate(over="ignore"):
        h = ix * np.int32(73856093)
        hy = iy * np.int32(19349663)
        hz = iz * np.int32(83492791) + np.int32(seed * 101390)
    px, py, pz = np.int32(73856093), np.int32(19349663), np.int32(83492791)
    out = np.zeros(len(x), np.float32)
    for dx in (0, 1):
        wx = fx if dx else 1 - fx
        with np.errstate(over="ignore"):
            hx_ = h + px * np.int32(dx)
        for dy in (0, 1):
            wxy = wx * (fy if dy else 1 - fy)
            with np.errstate(over="ignore"):
                hy_ = hy + py * np.int32(dy)
            for dz in (0, 1):
                with np.errstate(over="ignore"):
                    idx = (hx_ ^ hy_ ^ (hz + pz * np.int32(dz)))
                idx = (idx ^ (idx >> 13)) & _MASK
                out += wxy * (fz if dz else 1 - fz) * _TABLE.take(idx)
    return out


def noise3(P, freq, seed=0):
    return vnoise(P[:, 0] * freq, P[:, 1] * freq, P[:, 2] * freq, seed)


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    """a*(1-t) + b*t, touching only the pixels where t is non zero."""
    t = np.asarray(t, np.float32)
    out = a.copy()
    idx = np.flatnonzero(t > 0.002)
    if len(idx):
        k = t[idx][:, None]
        b = np.asarray(b, np.float32)
        out[idx] = out[idx] * (1 - k) + (b[idx] if b.ndim == 2 else b) * k
    return out


def g(x, s):
    return np.exp(-(x / s) ** 2)


# ---------------------------------------------------------------- rasteriser
class Atlas:
    def __init__(self, M, mat_index, size, vnormals):
        self.size = size
        W = H = size
        self.pos = np.zeros((H, W, 3), np.float32)
        self.nrm = np.zeros((H, W, 3), np.float32)
        self.face = -np.ones((H, W), np.int32)
        self.tu = np.zeros((H, W), np.float32)         # metres per texel along u
        self.tv = np.zeros((H, W), np.float32)
        strict = np.zeros((H, W), bool)
        co = np.array([tuple(p) for p in M.co], np.float64)
        for fi, (f, uv, m) in enumerate(zip(M.faces, M.uvs, M.mat)):
            if m != mat_index:
                continue
            for k in range(1, len(f) - 1):
                ids = (f[0], f[k], f[k + 1])
                uvs = (uv[0], uv[k], uv[k + 1])
                px = np.array([u * W - 0.5 for u, v in uvs])
                py = np.array([(1 - v) * H - 0.5 for u, v in uvs])
                area = (px[1] - px[0]) * (py[2] - py[0]) - (px[2] - px[0]) * (py[1] - py[0])
                if abs(area) < 1e-6:
                    continue
                x0, x1 = max(int(math.floor(px.min() - 1)), 0), min(int(math.ceil(px.max() + 1)), W - 1)
                y0, y1 = max(int(math.floor(py.min() - 1)), 0), min(int(math.ceil(py.max() + 1)), H - 1)
                if x1 < x0 or y1 < y0:
                    continue
                gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
                w = []
                d = []
                for a, b in ((1, 2), (2, 0), (0, 1)):
                    e = (px[b] - px[a]) * (gy - py[a]) - (py[b] - py[a]) * (gx - px[a])
                    w.append(e / area)
                    d.append(e * np.sign(area) / max(math.hypot(px[b] - px[a], py[b] - py[a]), 1e-6))
                dmin = np.minimum(np.minimum(d[0], d[1]), d[2])
                inside = dmin >= 0
                near = (dmin >= -0.75) & ~inside & ~strict[y0:y1 + 1, x0:x1 + 1]
                sel = inside | near
                if not sel.any():
                    continue
                w = np.clip(np.stack([w[0][sel], w[1][sel], w[2][sel]], 1), 0, 1)
                w /= w.sum(1, keepdims=True)
                ys, xs = gy[sel], gx[sel]
                P = co[list(ids)]
                self.pos[ys, xs] = w @ P
                self.nrm[ys, xs] = w @ vnormals[list(ids)]
                self.face[ys, xs] = fi
                du1, dv1 = uvs[1][0] - uvs[0][0], uvs[1][1] - uvs[0][1]
                du2, dv2 = uvs[2][0] - uvs[0][0], uvs[2][1] - uvs[0][1]
                det = du1 * dv2 - du2 * dv1
                if abs(det) > 1e-12:
                    e1, e2 = P[1] - P[0], P[2] - P[0]
                    Tu = (e1 * dv2 - e2 * dv1) / det / W
                    Tv = (e2 * du1 - e1 * du2) / det / H
                    self.tu[ys, xs] = np.linalg.norm(Tu)
                    self.tv[ys, xs] = np.linalg.norm(Tv)
                strict[gy[inside], gx[inside]] = True
        self.mask = self.face >= 0
        self.fill_dst, self.fill_src = fill_map(self.mask, 10)
        idx = np.nonzero(self.mask)
        self.idx = idx
        self.P = self.pos[idx]
        n = self.nrm[idx]
        self.N = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        xs, ys = idx[1], idx[0]
        self.U = ((xs + 0.5) / W).astype(np.float32)
        self.V = (1 - (ys + 0.5) / H).astype(np.float32)
        sem = getattr(M, "sem", None)
        if sem:
            # islands were packed apart (mg_unwrap): give the shaders the coordinates of their atlas rectangles
            back = np.array([sem.get(i, (0.0, 0.0, 1.0, 0.0, 0.0)) for i in range(len(M.faces))], np.float32)
            move = back[self.face[idx]]
            self.U = move[:, 0] + (self.U - move[:, 3]) / move[:, 2]
            self.V = move[:, 1] + (self.V - move[:, 4]) / move[:, 2]
        parts = sorted(set(M.part))
        lut = {p: i for i, p in enumerate(parts)}
        face_part = np.array([lut[p] for p in M.part], np.int32)
        self.partid = face_part[self.face[idx]]
        self.parts = lut

    def part(self, *names, prefix=False):
        out = np.zeros(len(self.P), bool)
        for n, i in self.parts.items():
            if (n in names) or (prefix and n.startswith(names)):
                out |= self.partid == i
        return out

    def image(self, values, fill):
        H = W = self.size
        ch = values.shape[1] if values.ndim > 1 else 1
        img = np.empty((H, W, ch), np.float32)
        img[:] = np.asarray(fill, np.float32)
        img[self.idx] = values.reshape(len(self.P), ch)
        return self.spread(img)

    def spread(self, img):
        flat = img.reshape(-1, img.shape[2])
        flat[self.fill_dst] = flat[self.fill_src]
        return img

    def normal_map(self, height, strength=1.0):
        """height: per covered pixel, metres."""
        H = W = self.size
        h = np.zeros((H, W), np.float32)
        h[self.idx] = height
        m = self.mask
        nrm = np.empty((H, W, 3), np.float32)
        slopes = []
        for axis, texel, sign in ((1, self.tu, 1.0), (0, self.tv, -1.0)):
            fwd = np.roll(h, -1, axis) - h
            bwd = h - np.roll(h, 1, axis)
            pf = np.roll(self.pos, -1, axis) - self.pos
            pb = self.pos - np.roll(self.pos, 1, axis)
            lim = np.maximum(texel, 1e-6) * 2.5
            okf = m & np.roll(m, -1, axis) & (np.linalg.norm(pf, axis=2) < lim)
            okb = m & np.roll(m, 1, axis) & (np.linalg.norm(pb, axis=2) < lim)
            cnt = okf.astype(np.float32) + okb.astype(np.float32)
            d = (np.where(okf, fwd, 0) + np.where(okb, bwd, 0)) / np.maximum(cnt, 1)
            slopes.append(sign * d / np.maximum(texel, 1e-6) * strength)
        sx, sy = slopes
        sx, sy = np.clip(sx, -1.6, 1.6), np.clip(sy, -1.6, 1.6)
        nz = 1.0 / np.sqrt(sx * sx + sy * sy + 1)
        nrm[..., 0] = -sx * nz * 0.5 + 0.5
        nrm[..., 1] = -sy * nz * 0.5 + 0.5
        nrm[..., 2] = nz * 0.5 + 0.5
        nrm[~m] = (0.5, 0.5, 1.0)
        return self.spread(nrm)


def fill_map(mask, n):
    """Flat indices (targets, sources) that pad the islands of `mask` by n pixels."""
    H, W = mask.shape
    src = np.where(mask.ravel(), np.arange(H * W, dtype=np.int64), -1).reshape(H, W)
    for _ in range(n):
        empty = src < 0
        if not empty.any():
            break
        new = src.copy()
        for axis, shift in ((0, 1), (0, -1), (1, 1), (1, -1)):
            other = np.roll(src, shift, axis)
            take = (new < 0) & (other >= 0)
            new[take] = other[take]
        src = new
    flat = src.ravel()
    dst = np.flatnonzero((flat >= 0) & ~mask.ravel())
    return dst, flat[dst]


def vertex_normals(M):
    co = np.array([tuple(p) for p in M.co], np.float64)
    vn = np.zeros_like(co)
    for f in M.faces:
        p = co[f]
        n = np.zeros(3)
        for i in range(len(f)):
            a, b = p[i], p[(i + 1) % len(f)]
            n += np.array([(a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]),
                           (a[0] - b[0]) * (a[1] + b[1])])
        vn[f] += n
    vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12)
    return vn


# ---------------------------------------------------------------- shading: skin
def lip_borders(x):
    """Upper / lower vermilion border heights for frontal x (matches the lip loops)."""
    hw = mg_head.MOUTH_HW + 0.0026
    s = np.clip(x / hw, -1, 1)
    a = np.abs(s)
    taper = np.maximum(0, 1 - s * s)
    zl = mg_head.MOUTH_Z + 0.0011 * a ** 2.2 - 0.00045 * np.exp(-(s / 0.18) ** 2)
    cup = np.exp(-((a - 0.24) / 0.15) ** 2) - 0.45 * np.exp(-(s / 0.11) ** 2)
    up = 0.0071 * taper ** 0.55 * (1 + 0.17 * cup)
    lo = -0.0088 * taper ** 0.52
    return zl + up, zl + lo, zl, a


def shade_skin(A):
    P, N = A.P, A.N
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    ax = np.abs(x)
    n = len(P)
    head = A.part("head", "ear")
    col = np.tile(np.array(PAL["skin"], np.float32), (n, 1))
    rough = np.full(n, 0.50, np.float32)
    height = (noise3(P, 1100, 3) - 0.5) * 0.00007 + (noise3(P, 420, 4) - 0.5) * 0.00006
    col *= (1 + 0.085 * (noise3(P, 55, 1) - 0.5) + 0.05 * (noise3(P, 180, 2) - 0.5))[:, None]
    col[:, 0] *= 1 + 0.05 * (noise3(P, 28, 5) - 0.5)
    front = head & (y < -0.02)
    warm = np.array(PAL["skin_warm"], np.float32)
    red = np.zeros(n, np.float32)
    red += 0.55 * g(ax - 0.043, 0.017) * g(z - 1.636, 0.014) * front
    red += 0.45 * g(x, 0.010) * g(z - 1.637, 0.008) * front
    red += 0.45 * A.part("ear")
    red += 0.25 * g(ax - 0.031, 0.02) * g(z - 1.676, 0.006) * front
    red += 0.18 * g(x, 0.028) * g(z - 1.576, 0.010) * front
    col = mix(col, warm, np.clip(red, 0, 1))
    # forehead a touch lighter, under-chin a touch darker
    col *= (1 + 0.035 * g(z - 1.72, 0.022) * front)[:, None]
    col *= (1 - 0.10 * sstep(1.585, 1.55, z) * head)[:, None]
    rough -= 0.07 * g(x, 0.014) * sstep(1.63, 1.66, z) * front
    rough -= 0.05 * g(x, 0.035) * g(z - 1.722, 0.02) * front
    # freckles across nose and cheeks
    fr = (noise3(P, 750, 7) > 0.80) & (noise3(P, 260, 8) > 0.45)
    fw = (g(x, 0.040) * g(z - 1.646, 0.014)) * front
    col *= (1 - 0.20 * fr * np.clip(fw * 1.4, 0, 1))[:, None]
    # ---- eye area
    dx = ax - mg_head.EYE_CX
    dz = z - mg_head.EYE_CZ
    rz = np.where(dz > 0, mg_head.LID_UP, mg_head.LID_LO)
    r = np.sqrt((dx / 0.0129) ** 2 + (dz / rz) ** 2)
    lidzone = front & (r < 2.6)
    shadow = sstep(2.3, 1.2, r) * np.where(dz > 0, 1.0, 0.45) * lidzone
    col = mix(col, np.array((0.47, 0.25, 0.20), np.float32), 0.40 * shadow)
    liner = sstep(1.30, 1.05, r) * np.where(dz > 0, 0.66, 0.30) * lidzone
    col = mix(col, np.array((0.17, 0.08, 0.06), np.float32), liner)
    water = sstep(1.04, 0.96, r) * lidzone
    col = mix(col, np.array((0.70, 0.40, 0.36), np.float32), 0.7 * water)
    rough = np.where(water > 0.5, 0.28, rough)
    # ---- eyebrows
    t = (ax - 0.0105) / 0.047
    zc = 1.6912 + 0.0045 * np.sin(np.pi * np.clip(t * 0.82, 0, 1)) - 0.0030 * np.clip((t - 0.72) / 0.28, 0, 1)
    half = 0.0041 * (1 - 0.55 * np.clip(t, 0, 1) ** 2)
    inb = sstep(-0.12, 0.14, t) * sstep(1.10, 0.80, t)
    dist = (z - zc) / np.maximum(half, 1e-4)
    core = sstep(1.45, 0.55, np.abs(dist)) * inb * front
    # hairs angle outward and up, steeper near the nose
    tilt = 0.45 + 0.75 * sstep(0.38, 0.05, t)
    ca, sa = np.cos(tilt), np.sin(tilt)
    along = ax * ca + z * sa
    across = -ax * sa + z * ca
    strand = vnoise(across * 2600, along * 420, ax * 0 + 3.0, 11)
    brow = np.clip(core * (0.84 + 0.34 * sstep(0.30, 0.70, strand)), 0, 1)
    col = mix(col, np.array(PAL["brow"], np.float32), brow * 0.93)
    height += brow * (strand - 0.5) * 0.00010
    # ---- nostrils
    under = sstep(-0.15, -0.60, N[:, 2])
    nost = g(ax - 0.0060, 0.0026) * g(z - 1.6266, 0.0021) * front
    col = mix(col, np.array((0.24, 0.09, 0.08), np.float32), np.clip(nost * (0.22 + 0.80 * under), 0, 0.9))
    # ---- lips
    zu, zl_, zline, s = lip_borders(x)
    in_x = sstep(1.0, 0.94, ax / (mg_head.MOUTH_HW + 0.0018))
    lip = sstep(0.0006, -0.0004, z - zu) * sstep(-0.0006, 0.0004, z - zl_) * in_x * (front & (y < -0.068))
    lipcol = np.tile(np.array(PAL["lip"], np.float32), (n, 1))
    lipcol *= (1 + 0.12 * (noise3(P, 500, 9) - 0.5))[:, None]
    lipcol *= np.where(z > zline, 0.90, 1.05)[:, None]
    col = col * (1 - (lip * 0.92)[:, None]) + lipcol * (lip * 0.92)[:, None]
    rough = rough * (1 - lip) + 0.33 * lip
    lines = vnoise(x * 1500, z * 180, y * 180, 13)
    height += lip * (lines - 0.5) * 0.00030
    seam = g(z - zline, 0.00075) * in_x * front * (y < -0.068)
    col = mix(col, np.array((0.23, 0.07, 0.07), np.float32), 0.75 * seam)
    # inner lid / mouth rim stays moist and warm
    # ---- nails and knuckles of the organic hand
    f, sdir, nn = hand_frame()
    chains = finger_chain("l")
    hand_px = A.part("palm") | A.part("finger_", prefix=True)
    if hand_px.any():
        nvec = np.array(nn, np.float32)
        for name, pts in chains.items():
            sel = A.part("finger_" + name)
            if not sel.any():
                continue
            a, b = np.array(pts[2], np.float32), np.array(pts[3], np.float32)
            axis = b - a
            L = float(np.linalg.norm(axis))
            axis /= L
            dorsal = -nvec.copy()
            if name == "thumb":
                dorsal = -nvec * 0.55 + np.array(sdir, np.float32) * 0.80
            dorsal -= axis * float(dorsal.dot(axis))
            dorsal /= np.linalg.norm(dorsal)
            lat = np.cross(axis, dorsal)
            rad = THUMB_RADIUS if name == "thumb" else dict((r_[0], r_[3]) for r_ in FINGERS)[name]
            rel = P - a
            tt = rel @ axis / L
            dd = rel @ dorsal / rad
            ll = rel @ lat / rad
            nail = sel & (dd > 0.35) & (((tt - 0.68) / 0.32) ** 2 + (ll / 0.62) ** 2 < 1.0)
            col[nail] = col[nail] * 0.35 + np.array((0.62, 0.34, 0.34), np.float32) * 0.65
            rough[nail] = 0.26
            height[nail] += 0.00018
            for k in (1, 2):
                q = np.array(pts[k], np.float32)
                along_ = (P - q) @ axis
                dn = (P - q) @ dorsal
                knuck = sel * g(along_, 0.0045) * (dn > 0)
                col = mix(col, warm, 0.45 * knuck)
                height += knuck * np.cos(along_ * 2 * np.pi / 0.0016) * 0.00010
    # wrist creases and elbow
    el = np.array(J["lowerarm"], np.float32)
    elbow = g(np.linalg.norm(P - el, axis=1), 0.030) * (N[:, 1] > 0.1)
    col = mix(col, warm, 0.40 * elbow)
    rough += 0.08 * elbow
    orm = np.stack([np.ones(n, np.float32), np.clip(rough, 0, 1), np.zeros(n, np.float32)], 1)
    return np.clip(col, 0, 1), orm, height


# ---------------------------------------------------------------- shading: suit and boots
def shade_suit(A):
    P, N = A.P, A.N
    x, y, z = P[:, 0], P[:, 1], P[:, 2]
    ax = np.abs(x)
    n = len(P)
    base = np.array(PAL["suit"], np.float32)
    alt = np.array(PAL["suit_alt"], np.float32)
    trim_c = np.array(PAL["suit_trim"], np.float32)
    col = np.tile(base, (n, 1))
    rough = np.full(n, 0.68, np.float32)
    torso = A.part("torso")
    legs = A.part("leg_l", "leg_r", "crotch")
    arm = A.part("arm_r", "cap_l")
    boot = A.part("boot")
    sole = A.part("sole")
    hem = A.part("hem_l")
    # woven fabric
    u1 = (x + y) * 2 * np.pi * 520
    u2 = z * 2 * np.pi * 520
    weave = np.sin(u1 + u2) * np.sin(u1 - u2)
    height = weave * 0.000045 + (noise3(P, 260, 21) - 0.5) * 0.00012
    col *= (1 + 0.10 * (noise3(P, 90, 22) - 0.5) + 0.05 * weave)[:, None]
    # ---- coloured panels
    cy = np.interp(z, [r[0] for r in __import__("mg_body").TORSO], [r[4] for r in __import__("mg_body").TORSO])
    side_panel = torso * sstep(0.020, 0.028, ax - 0.070) * g(y - cy, 0.050)
    side_panel = np.clip(sstep(0.35, 0.55, side_panel), 0, 1) * (z < 1.34)
    col = mix(col, alt, side_panel)
    lx = J["thigh"].x
    inner = legs * sstep(0.012, -0.006, ax - (lx - 0.028)) * sstep(0.86, 0.80, z)
    col = mix(col, alt, inner)
    outer = legs * sstep(0.030, 0.042, ax - lx) * sstep(0.92, 0.80, z) * sstep(0.56, 0.62, z)
    col = mix(col, alt, outer)
    rough -= 0.08 * np.clip(side_panel + inner + outer, 0, 1)
    # ---- seams: (mask, distance field)
    seams = []
    seams.append((torso & (ax > 0.085), np.abs(y - cy)))
    seams.append((torso, np.where(y < cy, np.abs(ax - 0.070 - 0.10 * np.clip(z - 1.20, 0, 1)), 1.0)))
    seams.append((torso, np.where(z < 1.3, np.abs(z - 1.245 + 0.018 * np.cos(x * 22)), 1.0)))
    seams.append((torso, np.where(y > cy, np.abs(ax - 0.052), 1.0)))
    seams.append((torso, np.where((y < cy) & (z < 1.25) & (z > 1.06), np.abs(x), 1.0)))
    seams.append((legs, np.where(ax > lx, np.abs(y - 0.0), 1.0)))
    seams.append((legs, np.abs(z - 0.605 - 0.25 * (ax - lx))))
    seams.append((legs, np.abs(z - 0.447 + 0.20 * (ax - lx))))
    seams.append((legs, np.where(z > 0.62, np.abs(z - 0.79 - 0.9 * (ax - lx)), 1.0)))
    seams.append((arm, np.abs((x + 0.30) * 0.76 - (z - 1.31) * 0.65)))
    for mask, d in seams:
        k = g(d, 0.0013) * mask
        height -= 0.00050 * k
        height += 0.00018 * g(d - 0.0030, 0.0012) * mask
        col = mix(col, trim_c, 0.70 * g(d, 0.0010) * mask)
        stitch = g(np.abs(d - 0.0028), 0.00045) * mask * (np.sin((x + y * 0.7 + z) * 2 * np.pi / 0.0042) > 0.25)
        col = mix(col, np.array((0.34, 0.37, 0.43), np.float32), 0.55 * stitch)
    # thin team-neutral piping along the side panels
    pipe = g(y - cy - 0.006, 0.0018) * torso * (ax > 0.085) * (z < 1.33)
    col = mix(col, np.array((0.30, 0.33, 0.40), np.float32), 0.6 * pipe)
    col = mix(col, trim_c, hem.astype(np.float32))
    rough = np.where(hem, 0.55, rough)
    # ---- boots
    bc = np.array(PAL["boot"], np.float32)
    b = boot.astype(np.float32)
    col = mix(col, bc, b)
    rough = np.where(boot, 0.46, rough)
    grain = (noise3(P, 420, 23) - 0.5)
    height = np.where(boot, grain * 0.00016 + (noise3(P, 70, 24) - 0.5) * 0.0007, height)
    col *= (1 + boot * 0.16 * grain)[:, None]
    ankx = J["foot"].x
    lace = boot & (N[:, 1] < -0.55) & (np.abs(ax - ankx) < 0.019) & (z > 0.135) & (z < 0.165)
    bars = (np.sin(z * 2 * np.pi / 0.012) > 0.1)
    col[lace & bars] = (0.20, 0.22, 0.27)
    height = np.where(lace, np.where(bars, 0.0009, -0.0003), height)
    toe = boot & (y < J["ball"].y - 0.048)
    col[toe] *= 0.72
    rough = np.where(toe, 0.36, rough)
    for d in (np.where(boot, np.abs(y - (J["ball"].y - 0.048)), 1.0), np.where(boot, np.abs(z - 0.140), 1.0),
              np.where(boot & (z > 0.14), np.abs(y - 0.012), 1.0)):
        k = g(d, 0.0015)
        height -= 0.0006 * k
        col = mix(col, trim_c, 0.6 * k)
    s = sole.astype(np.float32)
    col = mix(col, np.array((0.055, 0.058, 0.066), np.float32), s)
    rough = np.where(sole, 0.82, rough)
    tread = (np.sin(y * 2 * np.pi / 0.020) + 0.3 * np.sin(x * 2 * np.pi / 0.016) > 0.2)
    height = np.where(sole, np.where((N[:, 2] < -0.6) & tread, 0.0012, 0.0)
                      + np.where(np.abs(z - 0.008) < 0.0016, -0.0008, 0.0), height)
    orm = np.stack([np.ones(n, np.float32), np.clip(rough, 0, 1), np.zeros(n, np.float32)], 1)
    return np.clip(col, 0, 1), orm, height


# ---------------------------------------------------------------- shading: armour and hardware
def slot_mask(A, name):
    r = mg_gear.UV[name]
    m = (A.U >= r.u0 - 0.003) & (A.U <= r.u1 + 0.003) & (A.V >= r.v0 - 0.003) & (A.V <= r.v1 + 0.003)
    s = (A.U - r.u0) / (r.u1 - r.u0)
    t = (A.V - r.v0) / (r.v1 - r.v0)
    return m, s, t


def shade_armor(A):
    P, N = A.P, A.N
    n = len(P)
    light = np.array(PAL["armor"], np.float32)
    dark = np.array(PAL["armor_dark"], np.float32)
    metal = np.array(PAL["metal"], np.float32)
    core = np.array(PAL["cyber_core"], np.float32)
    col = np.tile(dark, (n, 1))
    rough = np.full(n, 0.45, np.float32)
    met = np.full(n, 0.55, np.float32)
    height = (noise3(P, 900, 31) - 0.5) * 0.000045
    tu = A.tu[A.idx]
    tv = A.tv[A.idx]
    wear = noise3(P, 140, 32)
    scratch = vnoise(P[:, 0] * 90 + P[:, 2] * 900, P[:, 1] * 90, P[:, 2] * 45 - P[:, 0] * 200, 33)

    def paint(mask, c, r, m):
        col[mask] = c
        rough[mask] = r
        met[mask] = m

    def panel_lines(mask, s, t, rect, inset=0.10, face_t0=0.16, lines=()):
        r = mg_gear.UV[rect]
        tt = (t - face_t0) / (1 - face_t0)
        w = tu * A.size * (r.u1 - r.u0)          # metres across the slot
        h = tv * A.size * (r.v1 - r.v0)
        dl = np.minimum(np.abs(s - inset), np.abs(s - (1 - inset))) * w
        dl = np.where((tt > inset) & (tt < 1 - inset), dl, 1.0)
        db = np.minimum(np.abs(tt - inset), np.abs(tt - (1 - inset))) * h
        db = np.where((s > inset) & (s < 1 - inset), db, 1.0)
        d = np.minimum(dl, db)
        for kind, pos in lines:
            if kind == "s":
                d = np.minimum(d, np.where((tt > inset) & (tt < 1 - inset), np.abs(s - pos) * w, 1.0))
            else:
                d = np.minimum(d, np.where((s > inset) & (s < 1 - inset), np.abs(tt - pos) * h, 1.0))
        face = mask & (t > face_t0)
        k = g(d, 0.0009) * face
        height[:] = height - 0.00055 * k
        col[:] = mix(col, core, 0.75 * k)
        # screws near the corners
        for cs in (inset * 1.9, 1 - inset * 1.9):
            for ct in (inset * 1.9, 1 - inset * 1.9):
                rr = np.sqrt(((s - cs) * w) ** 2 + ((tt - ct) * h) ** 2)
                sc = face & (rr < 0.0022)
                col[sc] = metal * 0.8
                met[sc] = 1.0
                rough[sc] = 0.3
                height[sc] = height[sc] + 0.0004 - 0.0005 * (rr[sc] < 0.0008)
        rim = mask & (t <= 0.14)
        col[rim] = dark * 0.85
        edge = face & ((s < 0.035) | (s > 0.965) | (tt < 0.035) | (tt > 0.965))
        col[edge] = np.minimum(col[edge] * 1.14, 1.0)
        met[edge] = np.maximum(met[edge], 0.7)
        rough[edge] = 0.3

    plates = [("chest", [("s", 0.62)]), ("back", [("t", 0.55)]), ("shin_l", [("t", 0.62)]),
              ("shin_r", [("t", 0.62)]), ("knee_l", []), ("knee_r", []), ("pauldron", [("t", 0.46)]),
              ("pauldron2", [])]
    for name, lines in plates:
        m, s, t = slot_mask(A, name)
        paint(m, light, 0.40, 0.18)
        panel_lines(m, s, t, name, lines=lines)
    for name in ("collar", "belt"):
        m, s, t = slot_mask(A, name)
        paint(m, dark, 0.52, 0.45)
        w = (P[:, 0] + P[:, 1] * 0.6)
        ridge = m & (np.sin(w * 2 * np.pi / 0.012) > 0.86)
        height[ridge] -= 0.0004
        col[ridge] *= 0.75
    for name in ("thigh", "dock", "strap", "band"):
        m, s, t = slot_mask(A, name)
        paint(m, dark, 0.50, 0.45)
    for name in ("pouch", "pouch2"):
        m, s, t = slot_mask(A, name)
        paint(m, np.array((0.16, 0.17, 0.21), np.float32), 0.78, 0.02)
        height[m] += (noise3(P[m], 500, 34) - 0.5) * 0.00025
    # cybernetic arm
    for name in ("fore_up", "fore_lo"):
        m, s, t = slot_mask(A, name)
        paint(m, light, 0.34, 0.55)
        tt = (t - 0.12) / 0.76
        seam = m & ((np.abs(tt - 0.22) < 0.014) | (np.abs(tt - 0.78) < 0.014) | (np.abs(np.sin(s * np.pi * 4)) < 0.035))
        col[seam] = core
        height[seam] -= 0.0005
        inlay = m & (tt > 0.3) & (tt < 0.7) & (np.abs(np.sin(s * np.pi * 2 + 0.8)) > 0.92)
        col[inlay] = dark
        rough[inlay] = 0.3
        met[inlay] = 0.85
    for name in ("palm",):
        m, s, t = slot_mask(A, name)
        paint(m, light * 0.92, 0.36, 0.6)
    for name in ("elbow", "wrist", "thumb"):
        m, s, t = slot_mask(A, name)
        paint(m, metal, 0.34, 0.95)
        ring = m & (np.abs(np.sin(t * np.pi * 9)) < 0.12)
        height[ring] -= 0.0003
        col[ring] *= 0.6
    m, s, t = slot_mask(A, "fingers")
    paint(m, metal * 1.05, 0.32, 0.9)
    seg = m & (np.abs(np.sin(t * np.pi * 9)) < 0.20)
    col[seg] *= 0.55
    tips = A.part("cyber") & m & (t > 0.74)
    col[tips] = core * 1.2
    rough[tips] = 0.6
    met[tips] = 0.2
    m, s, t = slot_mask(A, "core")
    paint(m, core, 0.42, 0.75)
    rib = m & (np.sin(t * np.pi * 70) > 0.4)
    height[rib] += 0.0006
    col[rib] = np.minimum(core * 1.7, 1)
    m, s, t = slot_mask(A, "emitter")
    paint(m, dark, 0.36, 0.75)
    vents = m & (np.abs(np.sin(s * np.pi * 14)) < 0.25) & (t > 0.34) & (t < 0.52)
    col[vents] = core * 0.6
    height[vents] -= 0.0008
    stripe = m & (np.abs(t - 0.62) < 0.012)
    col[stripe] = light
    m, s, t = slot_mask(A, "barrel")
    paint(m, metal * 0.85, 0.28, 1.0)
    bands = m & (np.abs(np.sin(t * np.pi * 16)) < 0.18) & (t < 0.7)
    col[bands] *= 0.5
    height[bands] -= 0.0004
    muzzle = m & (t > 0.77)
    col[muzzle] = (0.02, 0.02, 0.025)
    m, s, t = slot_mask(A, "cell")
    paint(m, light, 0.3, 0.4)
    caps = m & ((t < 0.42) | (t > 0.86))
    col[caps] = dark
    met[caps] = 0.85
    m, s, t = slot_mask(A, "blade")
    paint(m, np.array((0.74, 0.77, 0.80), np.float32), 0.22, 1.0)
    fuller = m & (np.abs(t - 0.5) < 0.07) & (s > 0.06) & (s < 0.7)
    col[fuller] = dark
    rough[fuller] = 0.35
    m, s, t = slot_mask(A, "hinge")
    paint(m, metal, 0.3, 1.0)
    m, s, t = slot_mask(A, "beacon")
    paint(m, dark * 0.9, 0.4, 0.6)
    panel = m & (np.abs(np.sin(s * np.pi * 6)) < 0.08)
    col[panel] = core
    height[panel] -= 0.0004
    # wear and scratches
    hard = met > 0.1
    col *= (1 + 0.10 * (wear - 0.5))[:, None]
    scr = (scratch > 0.83) & hard & (noise3(P, 36, 35) > 0.55)
    col[scr] = np.minimum(col[scr] * 1.22 + 0.03, 1.0)
    rough[scr] += 0.12
    height[scr] -= 0.00006
    grime = sstep(0.55, 0.85, noise3(P, 45, 36)) * sstep(0.25, -0.75, N[:, 2])
    col = mix(col, core, 0.28 * grime)
    rough += 0.10 * grime
    orm = np.stack([np.ones(n, np.float32), np.clip(rough, 0.05, 1), np.clip(met, 0, 1)], 1)
    return np.clip(col, 0, 1), orm, height


# ---------------------------------------------------------------- shading: hair, eyes, mouth, accent
def shade_hair(A):
    P = A.P
    n = len(P)
    hair = np.array(PAL["hair"], np.float32)
    hi = np.array(PAL["hair_hi"], np.float32)
    deep = hair * 0.45
    U, V = A.U, A.V
    cap = A.part("haircap")
    lock = A.part("lock", "pony")
    lash = A.part("lash")
    col = np.tile(hair, (n, 1))
    rough = np.full(n, 0.46, np.float32)
    # strands run along v
    s1 = vnoise(U * 1500, V * 26, U * 0, 41)
    s2 = vnoise(U * 620, V * 12, U * 0 + 5, 42)
    s3 = vnoise(U * 210, V * 5, U * 0 + 9, 43)
    strand = s1 * 0.45 + s2 * 0.35 + s3 * 0.20
    col = mix(col, deep, sstep(0.52, 0.30, strand))
    col = mix(col, hi, sstep(0.55, 0.78, strand) * 0.85)
    # root shadow and lighter tips on locks
    lv = np.clip((V - 0.06) / (0.495 - 0.06), 0, 1)
    col = mix(col, deep, sstep(0.25, 0.0, lv) * lock * 0.6)
    col = mix(col, hi, sstep(0.62, 1.0, lv) * lock * 0.35)
    cv = np.clip((V - 0.505) / (0.93 * 0.49), 0, 1)
    col = mix(col, deep, sstep(0.22, 0.0, cv) * cap * 0.35)
    height = (strand - 0.5) * 0.00085
    # shaved side: stubble over skin
    az = np.degrees(np.arctan2(P[:, 0], -(P[:, 1] - mg_hair.C.y)))
    z = P[:, 2]
    left = sstep(46, 62, az) * sstep(1.7455, 1.7385, z)
    aaz = np.abs(az)
    nape = sstep(120, 150, aaz) * sstep(1.668, 1.648, z)
    uc = np.maximum(left, nape) * cap
    dots = noise3(P, 1500, 44)
    stub = mix(np.tile(np.array(PAL["skin"], np.float32) * 0.62, (n, 1)), deep * 1.1, sstep(0.40, 0.62, dots))
    col = col * (1 - uc[:, None]) + stub * uc[:, None]
    rough = rough * (1 - uc) + 0.6 * uc
    height = np.where(uc > 0.5, (dots - 0.5) * 0.0004, height)
    # soften the hairline
    hl = cap * sstep(0.10, 0.0, cv)
    col = mix(col, np.array(PAL["skin"], np.float32) * 0.66, 0.55 * hl)
    col[lash] = (0.075, 0.035, 0.028)
    rough[lash] = 0.55
    height[lash] = 0
    orm = np.stack([np.ones(n, np.float32), np.clip(rough, 0, 1), np.zeros(n, np.float32)], 1)
    return np.clip(col, 0, 1), orm, height


def shade_eyes(A):
    n = len(A.P)
    U, V = A.U, A.V
    cu = np.where(U < 0.5, 0.25, 0.75)
    a = (U - cu) / 0.49
    b = (V - 0.25) / 0.49
    r = np.sqrt(a * a + b * b)
    phi = r / 0.5 * 1.75
    ang = np.arctan2(b, a)
    scl = np.tile(np.array((0.835, 0.800, 0.775), np.float32), (n, 1))
    scl = mix(scl, np.array((0.70, 0.46, 0.43), np.float32), sstep(0.75, 1.45, phi))
    veins = sstep(0.62, 0.80, vnoise(ang * 9, phi * 5, ang * 0, 51)) * sstep(0.7, 1.1, phi)
    scl = mix(scl, np.array((0.62, 0.22, 0.20), np.float32), 0.35 * veins)
    scl *= (1 - 0.14 * sstep(0.62, 0.46, phi) * 0)[:, None]
    iris_r, pupil_r = 0.485, 0.170
    t = np.clip((phi - pupil_r) / (iris_r - pupil_r), 0, 1)
    fib = vnoise(np.cos(ang) * 38 + 50, np.sin(ang) * 38 + 50, t * 2.5, 52) * 0.6 + \
        vnoise(np.cos(ang) * 90 + 90, np.sin(ang) * 90 + 90, t * 4, 53) * 0.4
    base = np.array(PAL["iris"], np.float32)
    iris = np.tile(base, (n, 1)) * (0.55 + 0.95 * fib)[:, None]
    iris = mix(iris, np.array((0.80, 0.55, 0.20), np.float32), sstep(0.38, 0.0, t) * 0.65)
    iris = mix(iris, base * 0.30, sstep(0.76, 1.0, t))
    col = mix(scl, iris, sstep(iris_r + 0.018, iris_r - 0.012, phi))
    col = mix(col, np.array((0.012, 0.012, 0.014), np.float32), sstep(pupil_r + 0.012, pupil_r - 0.012, phi))
    rough = np.full(n, 0.10, np.float32)
    orm = np.stack([np.ones(n, np.float32), rough, np.zeros(n, np.float32)], 1)
    return np.clip(col, 0, 1), orm, np.zeros(n, np.float32)


def shade_mouth(A):
    P = A.P
    n = len(P)
    U, V = A.U, A.V
    col = np.tile(np.array(PAL["mouth"], np.float32), (n, 1))
    rough = np.full(n, 0.55, np.float32)
    height = (noise3(P, 700, 61) - 0.5) * 0.0001
    teeth = A.part("teeth")
    tongue = A.part("tongue")
    bag = A.part("mouthbag")
    upper = V > 0.75
    v0 = np.where(upper, 0.755, 0.505)
    tv = (V - v0) / 0.24
    tu = (U - 0.505) / 0.49
    gum = np.maximum(sstep(0.74, 0.82, tv), sstep(0.13, 0.05, tv))
    ivory = np.array(PAL["teeth"], np.float32)
    tcol = np.tile(ivory, (n, 1)) * (1 + 0.08 * (noise3(P, 300, 62) - 0.5))[:, None]
    gap = g(np.abs(((tu * 14) % 1.0) - 0.5) - 0.5, 0.055)
    tcol = mix(tcol, ivory * 0.45, gap * 0.8)
    tcol = mix(tcol, np.array((0.80, 0.72, 0.55), np.float32), sstep(0.55, 0.75, tv) * 0.4)
    tcol = mix(tcol, np.array(PAL["gum"], np.float32), gum)
    col[teeth] = tcol[teeth]
    rough[teeth] = np.where(gum[teeth] > 0.5, 0.4, 0.22)
    height = np.where(teeth, -0.0004 * gap, height)
    tc = np.tile(np.array(PAL["tongue"], np.float32), (n, 1))
    pap = noise3(P, 1300, 63)
    tc *= (0.88 + 0.24 * pap)[:, None]
    tc = mix(tc, np.array(PAL["tongue"], np.float32) * 0.75, g(P[:, 0], 0.0012))
    col[tongue] = tc[tongue]
    rough[tongue] = 0.45
    height = np.where(tongue, (pap - 0.5) * 0.0005 - 0.0006 * g(P[:, 0], 0.0012), height)
    depth = sstep(0.006, 0.042, P[:, 1] - (np.min(P[:, 1]) if n else 0))
    # dark red, not black: a black interior reads as a hole through the head
    bc = mix(np.tile(np.array((0.46, 0.18, 0.18), np.float32), (n, 1)), np.array((0.17, 0.05, 0.055), np.float32),
             depth)
    col[bag] = bc[bag]
    orm = np.stack([np.ones(n, np.float32), np.clip(rough, 0, 1), np.zeros(n, np.float32)], 1)
    return np.clip(col, 0, 1), orm, height


def icon_masks(U, V):
    """Team icons as analytic shapes: R = triangle (team A), G = double ring (team B), B = trim."""
    n = len(U)
    mask = np.zeros((n, 3), np.float32)
    trim = V < 0.5
    mask[trim, 2] = 1.0
    for rect in (mg_gear.ICON_SHOULDER, mg_gear.ICON_CHEST):
        sel = (U >= rect.u0 - 0.02) & (U <= rect.u1 + 0.02) & (V >= rect.v0 - 0.02) & (V <= rect.v1 + 0.02)
        s = (U - rect.u0) / (rect.u1 - rect.u0) * 2 - 1
        t = (V - rect.v0) / (rect.v1 - rect.v0) * 2 - 1
        border = sel & (np.maximum(np.abs(s), np.abs(t)) > 0.84)
        mask[border, 2] = 1.0
        # upright triangle
        tri = (t > -0.50) & (t < 0.66) & (np.abs(s) < (0.66 - t) * 0.60)
        inner = (t > -0.30) & (np.abs(s) < (0.32 - t) * 0.55)
        mask[sel & tri & ~inner, 0] = 1.0
        rr = np.sqrt(s * s + t * t)
        rings = ((rr > 0.50) & (rr < 0.68)) | (rr < 0.24)
        mask[sel & rings, 1] = 1.0
    return mask


def shade_accent(A):
    return icon_masks(A.U, A.V)


DARK_BADGE = np.array((0.085, 0.095, 0.12), np.float32)


def accent_color(mask_img, team):
    c = np.array(TEAM[team]["color"], np.float32)
    ch = 0 if team == "A" else 1
    m = np.maximum(mask_img[..., ch], mask_img[..., 2])[..., None]
    return DARK_BADGE * (1 - m) + c * m


# ---------------------------------------------------------------- output
def save_png(bpy, path, arr, srgb=True):
    h, w = arr.shape[:2]
    arr = arr.astype(np.float32, copy=False)
    name = os.path.splitext(os.path.basename(path))[0]
    old = bpy.data.images.get(name)
    if old:
        bpy.data.images.remove(old)
    img = bpy.data.images.new(name, w, h, alpha=False)
    if not srgb:
        img.colorspace_settings.name = "Non-Color"
    rgba = np.empty((h, w, 4), np.float32)
    rgba[..., :3] = arr[::-1, :, :3]
    rgba[..., 3] = 1.0
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def bake_all(bpy, M, outdir, size_scale=1.0, verbose=True):
    os.makedirs(outdir, exist_ok=True)
    vn = vertex_normals(M)
    shaders = {"M_Skin": shade_skin, "M_Suit": shade_suit, "M_Armor": shade_armor, "M_Hair": shade_hair,
               "M_Eyes": shade_eyes, "M_Mouth": shade_mouth}
    files = {}
    for mname in MATERIALS:
        size = int(TEXSIZE[mname] * size_scale)
        A = Atlas(M, MAT[mname], size, vn)
        short = mname[2:]
        if mname == "M_Accent":
            mask = shade_accent(A)
            mimg = A.image(mask, (0, 0, 1))
            save_png(bpy, os.path.join(outdir, "T_Accent_Mask.png"), mimg, srgb=False)
            for team in ("A", "B"):
                save_png(bpy, os.path.join(outdir, "T_Accent_BaseColor_Team%s.png" % team),
                         accent_color(mimg, team))
            files[mname] = ["T_Accent_Mask.png", "T_Accent_BaseColor_TeamA.png", "T_Accent_BaseColor_TeamB.png"]
            continue
        col, orm, height = shaders[mname](A)
        save_png(bpy, os.path.join(outdir, "T_%s_BaseColor.png" % short), A.image(col, col.mean(0)))
        save_png(bpy, os.path.join(outdir, "T_%s_ORM.png" % short), A.image(orm, (1, 0.5, 0)), srgb=False)
        save_png(bpy, os.path.join(outdir, "T_%s_Normal.png" % short), A.normal_map(height), srgb=False)
        files[mname] = ["T_%s_BaseColor.png" % short, "T_%s_ORM.png" % short, "T_%s_Normal.png" % short]
        if verbose:
            print("baked", mname, size, "coverage %.2f" % (A.mask.mean()))
    return files
