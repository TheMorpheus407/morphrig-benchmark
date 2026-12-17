"""MORPHRIG outfit module.

Adds the hard-surface outfit (body armour, straps, the back cable), the
mechanical right arm and the two carried props to a meshlib.Geo.  The body,
the head and the left hand are produced by other modules and are never
touched here.

Conventions (Blender metres, +Z up, the character faces -Y, the character's
left is +X):

* hard parts float 3-8 mm off the suit surface,
* the winding rule of meshlib.loft is honoured (faces point outward when the
  ring is counter-clockwise seen from the tube's end),
* weights are either rigid ({bone: 1.0}) or reuse the suit's own weight
  functions so flexible parts deform with the body,
* every island uses one of the existing uvatlas rectangles.
"""
import math
import numpy as np

import skeleton_def as S
import body as B
import uvatlas as A
from meshlib import (loft, bridge, frame_ring, norm, lerp, smoothstep, blend_w,
                     add_w, scale_w, normalize_weights)

# ---------------------------------------------------------------------------
# frames
# ---------------------------------------------------------------------------
E_L = np.array(S.ARM_DIR)                 # left arm: shoulder -> wrist
E_R = np.array(S.ARM_DIR_R)               # right arm: elbow -> wrist
D_L = np.array(S.HAND_Z)                  # left dorsal (back of the hand)
D_R = np.array(S.DORSAL_R)                # right dorsal
U_R = np.array(S.ULNAR_R)                 # right ulnar (the back of the arm)
HX_R = np.array((0.0, -1.0, 0.0))         # right hand frame X (thumb side)
HY_R = E_R                                # right hand frame Y (fingers)
HZ_R = D_R                                # right hand frame Z (dorsal)

ARM_AX_L = np.array((0.0, -1.0, 0.0))     # left arm ring frame
ARM_AY_L = -D_L

FINGER_ORDER = ("thumb", "index", "middle", "ring", "pinky")


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def _res(detail, a, b, c):
    """Pick a resolution for the three LOD levels."""
    if detail >= 0.75:
        return a
    if detail >= 0.40:
        return b
    return c


def _ring_angles(ring, ax, ay):
    """Local angle of every ring vertex in the (ax, ay) basis."""
    c = np.mean(np.array(ring), axis=0)
    out = []
    for p in ring:
        d = np.asarray(p, dtype=float) - c
        out.append(math.atan2(float(np.dot(d, ay)), float(np.dot(d, ax))) % (2.0 * math.pi))
    return out, c


def _ring_sample(ring, angs, theta):
    """Point on a closed ring at the given local angle (linear on the polygon)."""
    n = len(ring)
    a = theta % (2.0 * math.pi)
    for j in range(n):
        a0 = angs[j]
        a1 = angs[(j + 1) % n]
        if a1 <= a0:
            a1 += 2.0 * math.pi
        if a0 <= a <= a1:
            t = (a - a0) / max(1e-9, a1 - a0)
            return lerp(np.asarray(ring[j], dtype=float),
                        np.asarray(ring[(j + 1) % n], dtype=float), t)
    return np.asarray(ring[0], dtype=float)


def _ring_normals(rings):
    """Outward normals for a stack of closed rings (row wise)."""
    out = []
    m = len(rings)
    for i, r in enumerate(rings):
        c = np.mean(np.array(r), axis=0)
        row = []
        for j in range(len(r)):
            t_ring = np.asarray(r[(j + 1) % len(r)], dtype=float) - np.asarray(r[j - 1], dtype=float)
            if i == 0:
                t_len = np.asarray(rings[1][j], dtype=float) - np.asarray(r[j], dtype=float)
            elif i == m - 1:
                t_len = np.asarray(r[j], dtype=float) - np.asarray(rings[m - 2][j], dtype=float)
            else:
                t_len = np.asarray(rings[i + 1][j], dtype=float) - np.asarray(rings[i - 1][j], dtype=float)
            n = np.cross(t_ring, t_len)
            if float(np.dot(n, np.asarray(r[j], dtype=float) - c)) < 0.0:
                n = -n
            row.append(norm(n))
        out.append(row)
    return out


def _interp_normal(ring, angs, normals, theta):
    n = len(ring)
    a = theta % (2.0 * math.pi)
    for j in range(n):
        a0 = angs[j]
        a1 = angs[(j + 1) % n]
        if a1 <= a0:
            a1 += 2.0 * math.pi
        if a0 <= a <= a1:
            t = (a - a0) / max(1e-9, a1 - a0)
            return norm(lerp(normals[j], normals[(j + 1) % n], t))
    return normals[0]


def _chamfer_prof(hw, hh, c, n=8):
    """Chamfered rectangle profile, counter-clockwise in the local plane."""
    c = min(c, hw * 0.8, hh * 0.8)
    prof = [(hw - c, hh), (hw, hh - c), (hw, -(hh - c)), (hw - c, -hh),
            (-(hw - c), -hh), (-hw, -(hh - c)), (-hw, hh - c), (-(hw - c), hh)]
    return prof[:n]


def _box_rings(center, ax, ay, half_len, hw, hh, chamfer=0.2, n=8):
    """Two rings of a chamfered box, extruded along ax x ay."""
    d = norm(np.cross(ax, ay))
    prof = _chamfer_prof(hw, hh, min(hw, hh) * chamfer, n)
    c = np.asarray(center, dtype=float)
    r0 = [c - d * half_len + ax * px + ay * py for (px, py) in prof]
    r1 = [c + d * half_len + ax * px + ay * py for (px, py) in prof]
    return [r0, r1]


def _cap(isl, ring_idx, center, w, tag=None, paint=None, flip=False):
    """Triangle fan cap on a ring of vertex indices."""
    c = np.asarray(center, dtype=float)
    ci = isl.vert(c, w, paint)
    n = len(ring_idx)
    for j in range(n):
        j2 = (j + 1) % n
        a, b = ring_idx[j], ring_idx[j2]
        ua = isl.uv(j / n, 0.5)
        ub = isl.uv((j + 1) / n, 0.5)
        um = isl.uv((j + 0.5) / n, 0.5)
        if flip:
            isl.face((a, b, ci), (ua, ub, um), tag)
        else:
            isl.face((a, ci, b), (ua, um, ub), tag)


# ---------------------------------------------------------------------------
# generic surface builders
# ---------------------------------------------------------------------------
def _slab(isl, outer, inner, weights=None, tag="armor", rim_tag="armor_dark",
          uv_flip=False, paint=None):
    """Closed shell between two grids with identical topology.

    outer/inner are lists of rows of points.  Rows run along the part and
    columns around it, so that cross(d_column, d_row) points out of the part
    and the outer surface is wound outwards.
    """
    R = len(outer)
    C = len(outer[0])
    uv_s = [j / C for j in range(C + 1)]
    if uv_flip:
        uv_s = [1.0 - s for s in uv_s]
    uv_t = [i / (R - 1) for i in range(R)]

    def w(i, j, p):
        if callable(weights):
            return weights(i, j, p)
        if weights is None:
            return {}
        return weights[i][j]

    pnt = (lambda i, j, q: paint) if paint else None
    idx_o = loft(isl, outer, weights=lambda i, j, p: w(i, j, p), flip=False,
                 face_tag=tag, uv_s=uv_s, uv_t=uv_t, paints=pnt)
    idx_i = loft(isl, inner, weights=lambda i, j, p: w(i, j, p), flip=True,
                 face_tag=tag, uv_s=uv_s, uv_t=uv_t, paints=pnt)

    def border(grid):
        loop = list(reversed(grid[0]))
        loop += [grid[r][0] for r in range(1, R)]
        loop += list(grid[R - 1][1:])
        loop += [grid[r][C - 1] for r in range(R - 2, 0, -1)]
        return loop

    loop_o = border(idx_o)
    loop_i = border(idx_i)
    n = len(loop_o)
    ua = [isl.uv(0.03, 0.04 + 0.92 * j / max(1, n - 1)) for j in range(n)]
    bridge(isl, loop_o, loop_i, ua, ua, face_tag=rim_tag)


def _patch(isl, pts, weights=None, tag="armor", rim_tag="armor_dark",
            uv_flip=False, off_in=0.0, off_out=0.004, paint=None):
    """Raised strip on a surface.  pts = rows of (point, normal) pairs."""
    outer = [[p + n * off_out for (p, n) in row] for row in pts]
    inner = [[p + n * off_in for (p, n) in row] for row in pts]
    _slab(isl, outer, inner, weights=weights, tag=tag, rim_tag=rim_tag,
          uv_flip=uv_flip, paint=paint)


def _surface_box(isl, p, n, ax, ay, half_len, hw, hh, weights, tag="armor",
                 rim_tag="armor_dark", chamfer=0.3, nside=8, paint=None):
    """A chamfered block sitting on a surface; the extrusion follows the normal."""
    ax = np.asarray(ax, dtype=float)
    ay = np.asarray(ay, dtype=float)
    n = np.asarray(n, dtype=float)
    if float(np.dot(np.cross(ax, ay), n)) < 0.0:
        ax, ay = ay, ax
    ctr = np.asarray(p, dtype=float) + n * half_len
    rings = _box_rings(ctr, ax, ay, half_len, hw, hh, chamfer, nside)
    idx = loft(isl, rings, weights=lambda i, j, q: weights(q), flip=False,
               face_tag=tag,
               paints=(lambda i, j, q: paint) if paint else None)
    d = norm(np.cross(ax, ay))
    _cap(isl, idx[0], ctr - d * half_len, weights(p), rim_tag, paint)
    _cap(isl, idx[1], ctr + d * half_len, weights(p), rim_tag, paint)
    return idx


def _band(isl, outer_rings, inner_rings, weights=None, tag="armor",
          rim_tag="armor_dark", uv_flip=False):
    """Closed ring band (a tube with wall thickness); the column direction wraps."""
    m = len(outer_rings)
    n = len(outer_rings[0])
    uv_s = [j / n for j in range(n + 1)]
    if uv_flip:
        uv_s = [1.0 - s for s in uv_s]
    uv_t = [i / (m - 1) for i in range(m)]

    def w(i, j, p):
        if callable(weights):
            return weights(i, j, p)
        if weights is None:
            return {}
        return weights[i][j]

    idx_o = loft(isl, outer_rings, weights=lambda i, j, p: w(i, j, p), flip=False,
                 face_tag=tag, uv_s=uv_s, uv_t=uv_t)
    idx_i = loft(isl, inner_rings, weights=lambda i, j, p: w(i, j, p), flip=True,
                 face_tag=tag, uv_s=uv_s, uv_t=uv_t)
    ua = [isl.uv(0.03, 0.5) for _ in range(n)]
    bridge(isl, list(reversed(idx_o[0])), list(reversed(idx_i[0])), ua, ua,
           face_tag=rim_tag)
    bridge(isl, idx_o[-1], idx_i[-1], ua, ua, face_tag=rim_tag)


def _tube(isl, rings, weights=None, tag="metal", cap_start=None, cap_end=None,
          uv_flip=False):
    """Simple closed tube (cables, plugs, small barrels)."""
    m = len(rings)
    n = len(rings[0])
    uv_s = [j / n for j in range(n + 1)]
    if uv_flip:
        uv_s = [1.0 - s for s in uv_s]
    uv_t = [i / (m - 1) for i in range(m)]
    idx = loft(isl, rings, weights=weights, flip=False, face_tag=tag,
               uv_s=uv_s, uv_t=uv_t)
    if cap_start:
        c = np.mean(np.array(rings[0]), axis=0)
        _cap(isl, idx[0], c, weights(0, 0, c) if callable(weights) else {}, tag)
    if cap_end:
        c = np.mean(np.array(rings[-1]), axis=0)
        _cap(isl, idx[-1], c, weights(m - 1, 0, c) if callable(weights) else {}, tag)
    return idx


# ---------------------------------------------------------------------------
# suit surface helpers (replicate body.py so parts sit exactly on the suit)
# ---------------------------------------------------------------------------
def _torso_n(z, k):
    """Outward normal of the torso surface."""
    t1 = B.torso_point(z, k + 0.5) - B.torso_point(z, k - 0.5)
    z0 = max(0.86, z - 0.008)
    z1 = min(1.54, z + 0.008)
    t2 = B.torso_point(z1, k) - B.torso_point(z0, k)
    return norm(np.cross(t1, t2))


def _torso_surf(z, k, off):
    return B.torso_point(z, k) + _torso_n(z, k) * off


def _torso_frame(z, k):
    """Point, outward normal and the two surface tangents of the torso."""
    p = B.torso_point(z, k)
    n = _torso_n(z, k)
    tk = norm(B.torso_point(z, k + 0.5) - B.torso_point(z, k - 0.5))
    tz = norm(B.torso_point(min(z + 0.01, 1.52), k) -
              B.torso_point(max(z - 0.01, 0.88), k))
    return p, n, tk, tz


def _torso_back_point(z, x):
    """Point on the back of the torso at height z and lateral position x."""
    cy, a, bf, bb, e = B.interp_table(B.TORSO, z)
    e2 = 2.0 / e
    t = min(1.0, abs(x) / a) ** e
    y = cy + bb * max(0.0, 1.0 - t) ** (1.0 / e2)
    return np.array((x, y, z))


def _arm_rings(side, detail):
    """Replicate body.build_body sleeve rings: list of (sd, ring points)."""
    rows = B.ARM
    if detail < 0.75:
        rows = [rows[i] for i in range(0, len(rows), 2)] + [rows[-1]]
        rows = sorted(set(rows))
    # the full torso table is used at every LOD: the shoulder ring is the
    # anchor for the pauldron and must stay valid when the torso is thinned.
    trows = B.TORSO
    loop_ik = B.armhole_loop(side)
    pts = [B.torso_point(trows[i][0], k % 32) for (i, k) in loop_ik]
    c_hole = np.mean(np.array(pts), axis=0)
    ring0 = []
    for p in pts:
        d = p - c_hole
        dist = np.linalg.norm(d)
        ring0.append(p + (d / dist * 0.060 - d) * 0.6)
    out = [(0.0, np.array(ring0))]
    for ri, (sd, rx, rz) in enumerate(rows):
        ring = B.arm_ring(side, sd, rx, rz)
        if ri <= 1:
            t = 0.45 if ri == 0 else 0.8
            c = B.arm_path(side, sd)
            cap = []
            for j in range(B.NARM):
                p = lerp(np.array(ring0[j]), np.array(ring[j]), t)
                cap.append(p + norm(p - c) * (0.010 if ri == 0 else 0.006))
            ring = np.array(cap)
        out.append((sd, np.array(ring)))
    last = out[-1][1]
    c = np.mean(last, axis=0)
    d = norm(B.arm_path(side, out[-1][0]) - B.arm_path(side, out[-1][0] - 0.02))
    out.append((out[-1][0] + 0.004, np.array([c + (p - c) * 0.84 - d * 0.004 for p in last])))
    out.append((out[-1][0] + 0.030, np.array([c + (p - c) * 0.80 - d * 0.030 for p in last])))
    return out


def _boot_rings(side, detail):
    """Replicate body.build_body boot rings: list of (z, ring points, u axis)."""
    rows = B.BOOT
    if detail < 0.75:
        rows = [B.BOOT[i] for i in (0, 2, 3, 4, 5, 6, 8, 10, 12, 13)]
    m = (lambda p: np.array((-p[0], p[1], p[2]))) if side == "r" else (lambda p: np.asarray(p))
    out = []
    for (by, bz, ty, tz, hw, cx) in rows:
        Bp = np.array((cx, by, bz))
        T = np.array((cx, ty, tz))
        c = (Bp + T) * 0.5
        u = norm(T - Bp)
        ru = float(np.linalg.norm(T - Bp)) * 0.5
        ring = frame_ring(m(c), np.array((1.0, 0.0, 0.0)), m(u), B.NBOOT, hw, ru,
                          2.3, math.radians(-90.0))
        out.append((bz, np.array(ring), m(u)))
    return out


def _leg_interp(z):
    """The LEG table runs from the hip (z=0.825) down to the ankle."""
    rows = B.LEG
    for i in range(len(rows) - 1):
        a, b = rows[i][0], rows[i + 1][0]
        if b <= z <= a:
            return rows[i], rows[i + 1], (a - z) / max(1e-9, a - b)
    if z >= rows[0][0]:
        return rows[0], rows[0], 0.0
    return rows[-1], rows[-1], 0.0


def _leg_point(z, side, az_deg):
    """Point on the leg surface for an arbitrary azimuth (true ellipse)."""
    r0, r1, t = _leg_interp(z)
    sx = 1.0 if side == "l" else -1.0
    az = math.radians(az_deg)
    c, s = math.cos(az), math.sin(az)

    def pt(r):
        ry = r[5] if s >= 0 else r[4]
        return np.array((sx * r[1] + r[3] * c, r[2] + ry * s, r[0]))

    return lerp(pt(r0), pt(r1), t)


def _leg_normal(z, side, az_deg):
    r0, r1, t = _leg_interp(z)
    sx = 1.0 if side == "l" else -1.0
    az = math.radians(az_deg)
    c, s = math.cos(az), math.sin(az)
    ry = r0[5] if s >= 0 else r0[4]
    rx = r0[3]
    return norm(np.array((sx * ry * c, rx * s, 0.0)))


# ---------------------------------------------------------------------------
# 1. chest plate
# ---------------------------------------------------------------------------
CHEST_ROWS = [
    (1.150, 21.0, 27.0),
    (1.200, 20.0, 28.0),
    (1.250, 19.0, 29.0),
    (1.300, 19.0, 29.0),
    (1.350, 20.0, 28.0),
    (1.400, 21.0, 27.0),
    (1.438, 22.0, 26.0),
]


def _chest_plate(geo, detail):
    isl = geo.island("chest_plate", "Armor", "Outfit", A.rect("Armor", "chest_plate"))
    isl.paint = "armor"
    rows = CHEST_ROWS
    if detail < 0.75:
        rows = [CHEST_ROWS[i] for i in (0, 2, 3, 4, 6)]
    if detail < 0.40:
        rows = [CHEST_ROWS[i] for i in (0, 3, 6)]
    C = _res(detail, 15, 10, 6)
    R = len(rows)
    outer, inner = [], []
    for i, (z, k0, k1) in enumerate(rows):
        ro, ri = [], []
        for j in range(C):
            u = j / (C - 1)
            v = i / (R - 1)
            k = k0 + (k1 - k0) * u
            bulge = 0.005 + 0.003 * math.sin(math.pi * u) * math.sin(math.pi * v)
            ro.append(_torso_surf(z, k, bulge))
            ri.append(_torso_surf(z, k, 0.002))
        outer.append(ro)
        inner.append(ri)

    _slab(isl, outer, inner, weights=lambda i, j, p: B.torso_w(p),
          tag="armor", rim_tag="armor_dark")

    # small emissive core at socket_fx_core
    core = np.array(S.BONE_BY_NAME["socket_fx_core"]["head"])
    fwd = np.array((0.0, -1.0, 0.0))
    nseg = _res(detail, 16, 10, 8)
    rings = []
    for t, r in ((-0.008, 0.019), (0.010, 0.022), (0.015, 0.020)):
        rings.append(frame_ring(core + fwd * t, np.array((1.0, 0.0, 0.0)),
                                np.array((0.0, 0.0, 1.0)), nseg, r, r * 0.9, 2.0, 0.0))
    idx = loft(isl, rings, weights=lambda i, j, p: {"spine_03": 1.0},
               flip=False, face_tag="metal")
    _cap(isl, idx[0], core + fwd * (-0.008), {"spine_03": 1.0}, "metal")
    lens = [frame_ring(core + fwd * t, np.array((1.0, 0.0, 0.0)),
                       np.array((0.0, 0.0, 1.0)), nseg, r, r * 0.9, 2.0, 0.0)
            for t, r in ((0.015, 0.018), (0.018, 0.015))]
    lidx = loft(isl, lens, weights=lambda i, j, p: {"spine_03": 1.0},
                flip=False, face_tag="glass",
                paints=lambda i, j, p: {"emis": 1.0})
    _cap(isl, lidx[-1], core + fwd * 0.018, {"spine_03": 1.0}, "glass",
         {"emis": 1.0})

    # raised centre ridge
    ridge = []
    for z in (1.170, 1.230, 1.300, 1.360, 1.420) if detail >= 0.75 else \
             ((1.170, 1.300, 1.420) if detail >= 0.40 else (1.170, 1.420)):
        row = []
        for k in (23.78, 24.0, 24.22):
            row.append((B.torso_point(z, k), _torso_n(z, k)))
        ridge.append(row)
    _patch(isl, ridge, weights=lambda i, j, p: B.torso_w(p), off_in=0.004,
           off_out=0.011)

    # side vents
    nvent = _res(detail, 6, 3, 1)
    for vi in range(nvent):
        vz = 1.238 + 0.032 * (vi // 2)
        vk = 21.4 if (vi % 2 == 0) else 26.6
        p, n, tk, tz = _torso_frame(vz, vk)
        _surface_box(isl, p + n * 0.004, n, tk, tz, 0.005, 0.016, 0.005,
                     lambda q: B.torso_w(q), tag="armor", rim_tag="armor_dark")

    # team accent panels
    for (az, ak) in ((1.352, 20.6), (1.352, 27.4)):
        p, n, tk, tz = _torso_frame(az, ak)
        _surface_box(isl, p + n * 0.004, n, tk, tz, 0.0022, 0.011, 0.005,
                     lambda q: B.torso_w(q), tag="accent", rim_tag="armor_dark",
                     paint={"accent": 1.0})
    return isl


# ---------------------------------------------------------------------------
# 2. back unit + cable plug
# ---------------------------------------------------------------------------
BACK_ROWS = [
    (1.205, 5.0, 11.0),
    (1.250, 4.4, 11.6),
    (1.300, 4.0, 12.0),
    (1.350, 4.4, 11.6),
    (1.398, 5.2, 10.8),
]


def _back_unit(geo, detail):
    isl = geo.island("back_unit", "Armor", "Outfit", A.rect("Armor", "back_unit"))
    isl.paint = "armor"
    rows = BACK_ROWS
    if detail < 0.75:
        rows = [BACK_ROWS[i] for i in (0, 2, 4)]
    if detail < 0.40:
        rows = [BACK_ROWS[i] for i in (0, 4)]
    C = _res(detail, 13, 9, 5)
    R = len(rows)
    outer, inner = [], []
    for i, (z, k0, k1) in enumerate(rows):
        ro, ri = [], []
        for j in range(C):
            u = j / (C - 1)
            v = i / (R - 1)
            k = k0 + (k1 - k0) * u
            bulge = 0.005 + 0.0035 * math.sin(math.pi * u) * math.sin(math.pi * v)
            ro.append(_torso_surf(z, k, bulge))
            ri.append(_torso_surf(z, k, 0.002))
        outer.append(ro)
        inner.append(ri)
    _slab(isl, outer, inner, weights=lambda i, j, p: B.torso_w(p),
          tag="armor", rim_tag="armor_dark")

    plug = geo.island("cable_plug", "Armor", "Outfit", A.rect("Armor", "cable_plug"))
    plug.paint = "metal"
    c1 = np.array(S.CABLE1)
    base = _torso_back_point(c1[2], c1[0])
    n = norm(np.array((c1[0], c1[1] - 0.013, 0.0)))
    ax = np.array((1.0, 0.0, 0.0))
    ay = norm(np.cross(ax, n))
    nseg = _res(detail, 12, 8, 6)
    rings = []
    for t, r in ((-0.004, 0.016), (0.008, 0.016), (0.012, 0.013), (0.020, 0.011)):
        rings.append(frame_ring(base + n * t, ax, ay, nseg, r, r, 2.0, 0.0))
    _tube(plug, rings, weights=lambda i, j, p: {"spine_03": 1.0}, tag="metal",
          cap_start=True)

    # cooling fins across the back unit
    nfin = _res(detail, 6, 3, 2)
    for fi in range(nfin):
        fz = 1.222 + 0.024 * fi
        fin = []
        for z in (fz - 0.005, fz + 0.005):
            row = []
            for k in (5.2, 6.6, 8.0, 9.4, 10.8):
                row.append((B.torso_point(z, k), _torso_n(z, k)))
            fin.append(row)
        _patch(isl, fin, weights=lambda i, j, p: B.torso_w(p), off_in=0.004,
               off_out=0.011)
    return isl


# ---------------------------------------------------------------------------
# 3. pauldron (left shoulder only)
# ---------------------------------------------------------------------------
def _pauldron(geo, detail):
    isl = geo.island("pauldron_l", "Armor", "Outfit", A.rect("Armor", "pauldron_l"))
    isl.paint = "armor"
    arcs = _res(detail, 15, 10, 8)
    arm = _arm_rings("l", detail)
    picks = [0, 1, 2, 3, 4]
    if detail < 0.75:
        picks = [0, 1, 3, 4]
    if detail < 0.40:
        picks = [0, 2, 4]
    rows = [arm[i] for i in picks if i < len(arm)]
    R = len(rows)
    nrm = _ring_normals([r for (_, r) in rows])
    outer, inner = [], []
    for i, (sd, ring) in enumerate(rows):
        angs, c = _ring_angles(ring, ARM_AX_L, ARM_AY_L)
        ro, ri = [], []
        for j in range(arcs):
            u = j / (arcs - 1)
            th = math.radians(270.0 - 86.0 + 172.0 * u)
            p = _ring_sample(ring, angs, th)
            nn = _interp_normal(ring, angs, nrm[i], th)
            ro.append(p + nn * (0.012 - 0.003 * abs(2.0 * u - 1.0)))
            ri.append(p + nn * 0.0025)
        outer.append(ro)
        inner.append(ri)

    _slab(isl, outer, inner, weights=lambda i, j, p: B.arm_w(rows[i][0], "l"),
          tag="armor", rim_tag="armor_dark")

    # raised ridge over the top of the pauldron
    pts = []
    for i, (sd, ring) in enumerate(rows) if detail >= 0.40 else []:
        angs, c = _ring_angles(ring, ARM_AX_L, ARM_AY_L)
        row = []
        for th in (256.0, 270.0, 284.0):
            a = math.radians(th)
            row.append((_ring_sample(ring, angs, a),
                        _interp_normal(ring, angs, nrm[i], a)))
        pts.append(row)
    if detail >= 0.40:
        _patch(isl, pts, weights=lambda i, j, p: B.arm_w(rows[i][0], "l"),
               off_in=0.004, off_out=0.013)

    # team accent chevron across the pauldron
    if detail >= 0.40 and len(rows) >= 3:
        pts = []
        for i, (sd, ring) in enumerate(rows[1:3]):
            angs, c = _ring_angles(ring, ARM_AX_L, ARM_AY_L)
            row = []
            for th in (246.0, 270.0, 294.0):
                a = math.radians(th)
                row.append((_ring_sample(ring, angs, a),
                            _interp_normal(ring, angs, nrm[i + 1], a)))
            pts.append(row)
        _patch(isl, pts, weights=lambda i, j, p: B.arm_w(rows[i + 1][0], "l"),
               off_in=0.010, off_out=0.0135, tag="accent", rim_tag="armor_dark",
               paint={"accent": 1.0})
    return isl


# ---------------------------------------------------------------------------
# 4. collar
# ---------------------------------------------------------------------------
COLLAR_PROFILE = [
    (1.519, 0.094),
    (1.528, 0.084),
    (1.540, 0.074),
    (1.552, 0.067),
    (1.564, 0.064),
    (1.576, 0.069),
]


def _collar(geo, detail):
    isl = geo.island("collar", "Armor", "Outfit", A.rect("Armor", "collar"))
    isl.paint = "armor"
    prof = COLLAR_PROFILE
    if detail < 0.75:
        prof = [COLLAR_PROFILE[i] for i in (0, 2, 4)]
    if detail < 0.40:
        prof = [COLLAR_PROFILE[i] for i in (0, 3)]
    nseg = _res(detail, 30, 20, 14)
    rings_o, rings_i = [], []
    for (z, r) in prof:
        r = r + 0.002
        ctr = np.array((0.0, 0.020, z))
        rings_o.append(frame_ring(ctr, np.array((1.0, 0.0, 0.0)),
                                   np.array((0.0, 1.0, 0.0)), nseg, r, r, 2.2, 0.0))
        rings_i.append(frame_ring(ctr, np.array((1.0, 0.0, 0.0)),
                                   np.array((0.0, 1.0, 0.0)), nseg, r - 0.007,
                                   r - 0.007, 2.2, 0.0))
    _band(isl, rings_o, rings_i, weights=lambda i, j, p: B.torso_w(p),
          tag="armor", rim_tag="armor_dark")
    return isl


# ---------------------------------------------------------------------------
# 5. belt + buckle
# ---------------------------------------------------------------------------
BELT_ROWS = [0.972, 0.998, 1.024]


def _belt(geo, detail):
    isl = geo.island("belt", "Armor", "Outfit", A.rect("Armor", "belt"))
    isl.paint = "armor"
    rows = BELT_ROWS
    if detail < 0.75:
        rows = [BELT_ROWS[0], BELT_ROWS[2]]
    nseg = _res(detail, 36, 24, 12)
    rings_o, rings_i = [], []
    for z in rows:
        ro, ri = [], []
        for k in range(nseg):
            kk = k * 32.0 / nseg
            ro.append(_torso_surf(z, kk, 0.009))
            ri.append(_torso_surf(z, kk, 0.003))
        rings_o.append(ro)
        rings_i.append(ri)
    _band(isl, rings_o, rings_i, weights=lambda i, j, p: B.torso_w(p),
          tag="armor", rim_tag="armor_dark")

    zc = 0.998
    p = B.torso_point(zc, 24)
    n = _torso_n(zc, 24)
    ax = np.array((1.0, 0.0, 0.0))
    ay = norm(np.cross(ax, n))
    ctr = p + n * 0.013
    rings = _box_rings(ctr, ax, ay, 0.030, 0.019, 0.013, 0.25, 8)
    idx = loft(isl, rings, weights=lambda i, j, q: B.torso_w(q), flip=False,
               face_tag="metal")
    d = norm(np.cross(ax, ay))
    _cap(isl, idx[0], ctr - d * 0.030, B.torso_w(p), "metal")
    _cap(isl, idx[1], ctr + d * 0.030, B.torso_w(p), "metal")

    # hard tabs on the belt
    ntab = _res(detail, 6, 3, 1)
    for ti in range(ntab):
        vz = 0.998
        vk = 3.0 + 26.0 * ti / max(1, ntab - 1)
        p, n, tk, tz = _torso_frame(vz, vk)
        _surface_box(isl, p + n * 0.008, n, tk, tz, 0.004, 0.018, 0.013,
                     lambda q: B.torso_w(q), tag="metal", rim_tag="armor_dark")
    return isl


# ---------------------------------------------------------------------------
# 6. hip plates
# ---------------------------------------------------------------------------
HIP_ROWS = [
    (0.938, -6.0, 0.5),
    (0.975, -6.5, 0.5),
    (1.012, -5.5, 0.5),
]


def _hip_plates(geo, detail):
    for side in ("l", "r"):
        flip = (side == "r")
        isl = geo.island("hip_plate_%s" % side, "Armor", "Outfit",
                         A.rect("Armor", "hip_plate"))
        isl.paint = "armor"
        rows = HIP_ROWS
        if detail < 0.75:
            rows = [HIP_ROWS[i] for i in (0, 2)]
        if detail < 0.40:
            rows = [HIP_ROWS[0], HIP_ROWS[2]]
        C = _res(detail, 11, 8, 6)
        R = len(rows)
        outer, inner = [], []
        for i, (z, k0, k1) in enumerate(rows):
            ro, ri = [], []
            for j in range(C):
                u = j / (C - 1)
                v = i / max(1, R - 1)
                if flip:
                    k = (32.0 - k1) + (k1 - k0) * u
                else:
                    k = k0 + (k1 - k0) * u
                bulge = 0.005 + 0.003 * math.sin(math.pi * u) * math.sin(math.pi * v)
                ro.append(_torso_surf(z, k, bulge))
                ri.append(_torso_surf(z, k, 0.002))
            outer.append(ro)
            inner.append(ri)
        _slab(isl, outer, inner, weights=lambda i, j, p: B.torso_w(p),
              tag="armor", rim_tag="armor_dark", uv_flip=flip)
        ridge = []
        for i, (z, k0, k1) in enumerate(rows) if detail >= 0.40 else []:
            row = []
            for u in (0.30, 0.50, 0.70):
                if flip:
                    k = (32.0 - k1) + (k1 - k0) * u
                else:
                    k = k0 + (k1 - k0) * u
                row.append((B.torso_point(z, k), _torso_n(z, k)))
            ridge.append(row)
        if detail >= 0.40:
            _patch(isl, ridge, weights=lambda i, j, p: B.torso_w(p),
                   off_in=0.004, off_out=0.011, uv_flip=flip)
    return None


# ---------------------------------------------------------------------------
# 7. thigh strap + plate
# ---------------------------------------------------------------------------
STRAP_Z = [0.668, 0.695, 0.722]


def _thigh_strap(geo, detail):
    side = "l"
    strap = geo.island("thigh_strap", "Suit", "Outfit", A.rect("Suit", "strap"))
    strap.paint = "strap"
    zs = STRAP_Z
    if detail < 0.75:
        zs = [STRAP_Z[0], STRAP_Z[2]]
    rings_o, rings_i = [], []
    for z in zs:
        ro, ri = [], []
        nsamp = _res(detail, B.NLEG, 14, 10)
        for j in range(nsamp):
            az = B.LEG_A0[side] + 360.0 * j / nsamp
            p = _leg_point(z, side, az)
            nn = _leg_normal(z, side, az)
            ro.append(p + nn * 0.008)
            ri.append(p + nn * 0.0015)
        rings_o.append(ro)
        rings_i.append(ri)
    _band(strap, rings_o, rings_i,
          weights=lambda i, j, p: B.leg_w(p[2], side), tag="strap", rim_tag="strap")

    pl = geo.island("thigh_strap_plate", "Armor", "Outfit",
                    A.rect("Armor", "thigh_strap"))
    pl.paint = "armor"
    C = _res(detail, 7, 5, 4)
    outer, inner = [], []
    for z in (0.672, 0.695, 0.718):
        ro, ri = [], []
        for j in range(C):
            u = j / (C - 1)
            az = 270.0 - 26.0 + 52.0 * u
            p = _leg_point(z, side, az)
            nn = _leg_normal(z, side, az)
            ro.append(p + nn * (0.013 + 0.005 * math.sin(math.pi * u)))
            ri.append(p + nn * 0.005)
        outer.append(ro)
        inner.append(ri)
    _slab(pl, outer, inner, weights=lambda i, j, p: B.leg_w(p[2], side),
          tag="armor", rim_tag="armor_dark")
    nbolt = _res(detail, 4, 2, 2)
    for bi in range(nbolt):
        az = 248.0 + 44.0 * bi / max(1, nbolt - 1)
        z = 0.695
        p = _leg_point(z, side, az)
        nn = _leg_normal(z, side, az)
        ctr = p + nn * 0.014
        rings = [frame_ring(ctr + nn * t, norm(np.cross(nn, np.array((0.0, 0.0, 1.0)))),
                            np.array((0.0, 0.0, 1.0)), 8, r, r, 2.0, 0.0)
                 for t, r in ((-0.0015, 0.0035), (0.0015, 0.0035))]
        idx = loft(pl, rings, weights=lambda i, j, q: B.leg_w(q[2], side),
                   flip=False, face_tag="metal")
        _cap(pl, idx[-1], ctr + nn * 0.0015, B.leg_w(p[2], side), "metal")
    return None


# ---------------------------------------------------------------------------
# 8. beacon dock
# ---------------------------------------------------------------------------
def _beacon_dock(geo, detail):
    isl = geo.island("beacon_dock", "Armor", "Outfit", A.rect("Armor", "beacon_dock"))
    isl.paint = "armor"
    dock = np.array(S.BEACON_DOCK)
    out = norm(np.array((1.0, 0.10, 0.0)))
    base = dock - out * 0.012
    ax = np.array((0.0, 0.0, 1.0))
    ay = norm(np.cross(ax, out))
    nseg = _res(detail, 12, 8, 6)
    rings = []
    for t, r in ((-0.010, 0.020), (0.002, 0.023), (0.014, 0.022), (0.026, 0.018)):
        rings.append(frame_ring(base + out * t, ax, ay, nseg, r, r, 2.0, 0.0))
    _tube(isl, rings, weights=lambda i, j, p: B.hip_w(p), tag="armor",
          cap_start=True)
    for s in (-1.0, 1.0):
        c = dock + ay * (s * 0.026) + out * 0.006
        pr = _box_rings(c, ax, ay, 0.016, 0.007, 0.011, 0.3, 6)
        idx = loft(isl, pr, weights=lambda i, j, q: B.hip_w(q), flip=False,
                   face_tag="armor")
        d = norm(np.cross(ax, ay))
        _cap(isl, idx[0], c - d * 0.014, B.hip_w(c), "armor")
        _cap(isl, idx[1], c + d * 0.014, B.hip_w(c), "armor")

    # team accent strip on the dock
    if detail >= 0.75:
        c = dock + out * 0.014 + ax * 0.020
        rings = _box_rings(c, ax, ay, 0.0025, 0.013, 0.005, 0.3, 6)
        idx = loft(isl, rings, weights=lambda i, j, q: B.hip_w(q), flip=False,
                   face_tag="accent", paints=lambda i, j, q: {"accent": 1.0})
        d = norm(np.cross(ax, ay))
        _cap(isl, idx[0], c - d * 0.0025, B.hip_w(c), "accent", {"accent": 1.0})
        _cap(isl, idx[1], c + d * 0.0025, B.hip_w(c), "accent", {"accent": 1.0})
    return isl


# ---------------------------------------------------------------------------
# 9. leg armour: knee guard, shin guard, boot sole, ankle guard
# ---------------------------------------------------------------------------
def _leg_guard(geo, detail, name, rect, zs, az_span, side, uv_flip, out_min,
               out_max):
    isl = geo.island("%s_%s" % (name, side), "Armor", "Outfit", A.rect("Armor", rect))
    isl.paint = "armor"
    C = _res(detail, 11, 8, 6)
    R = len(zs)
    outer, inner = [], []
    for i, z in enumerate(zs):
        ro, ri = [], []
        for j in range(C):
            u = j / (C - 1)
            v = i / max(1, R - 1)
            az = az_span[0] + (az_span[1] - az_span[0]) * u
            p = _leg_point(z, side, az)
            nn = _leg_normal(z, side, az)
            off = out_min + (out_max - out_min) * math.sin(math.pi * u) * math.sin(math.pi * v)
            ro.append(p + nn * off)
            ri.append(p + nn * (out_min - 0.001))
        outer.append(ro)
        inner.append(ri)
    _slab(isl, outer, inner, weights=lambda i, j, p: B.leg_w(p[2], side),
          tag="armor", rim_tag="armor_dark", uv_flip=uv_flip)
    if name == "knee_guard":
        pts = []
        for z in zs:
            row = []
            for az in (263.0, 270.0, 277.0):
                p = _leg_point(z, side, az)
                row.append((p, _leg_normal(z, side, az)))
            pts.append(row)
        _patch(isl, pts, weights=lambda i, j, p: B.leg_w(p[2], side),
               off_in=0.005, off_out=0.013, uv_flip=uv_flip)
        for azc in ((az_span[0] + 4.0, az_span[1] - 4.0) if detail >= 0.40 else ()):
            p, nn = _leg_point(zs[1], side, azc), _leg_normal(zs[1], side, azc)
            tk = norm(np.cross(nn, np.array((0.0, 0.0, 1.0))))
            _surface_box(isl, p, nn, tk, np.array((0.0, 0.0, 1.0)), 0.004,
                         0.016, 0.012, lambda q: B.leg_w(q[2], side),
                         tag="armor", rim_tag="armor_dark")
    elif detail >= 0.40:
        for azc in (244.0, 296.0):
            pts = []
            for z in zs:
                row = []
                for az in (azc - 4.0, azc, azc + 4.0):
                    p = _leg_point(z, side, az)
                    row.append((p, _leg_normal(z, side, az)))
                pts.append(row)
            _patch(isl, pts, weights=lambda i, j, p: B.leg_w(p[2], side),
                   off_in=0.004, off_out=0.011, uv_flip=uv_flip)
    return isl


def _boot_sole(geo, detail, side):
    isl = geo.island("boot_sole_%s" % side, "Armor", "Outfit",
                     A.rect("Armor", "boot_sole"))
    isl.paint = "rubber"
    m = (lambda p: np.array((-p[0], p[1], p[2]))) if side == "r" else (lambda p: np.asarray(p))
    plan = [(0.046, 0.024), (0.030, 0.030), (0.012, 0.037), (-0.004, 0.044),
            (-0.024, 0.049), (-0.050, 0.051), (-0.080, 0.051), (-0.110, 0.048),
            (-0.140, 0.042), (-0.168, 0.034), (-0.192, 0.024), (-0.206, 0.012),
            (-0.212, 0.003)]
    if detail < 0.75:
        plan = plan[::2]
    if detail < 0.40:
        plan = plan[::3]
    C = _res(detail, 7, 5, 4)
    R = len(plan)
    outer, inner = [], []
    for i, (y, hw) in enumerate(plan):
        cx = 0.096 + (0.111 - 0.096) * max(0.0, min(1.0, (0.046 - y) / 0.258))
        ro, ri = [], []
        for j in range(C):
            u = j / (C - 1)
            x = cx + (u - 0.5) * 2.0 * hw
            ro.append(m(np.array((x, y, 0.0))))
            ri.append(m(np.array((x, y, 0.013))))
        outer.append(ro)
        inner.append(ri)
    # rows run from the heel to the toe (-y); cross(d_col=+x, d_row=-y) = -z,
    # so the flat bottom is the outer grid.
    _slab(isl, outer, inner, weights=lambda i, j, p: B.boot_w(9, side),
          tag="rubber", rim_tag="rubber", uv_flip=(side == "r"))

    # heel block
    nseg = _res(detail, 20, 15, 10)
    rings = []
    for z, hw in ((0.011, 0.036), (0.020, 0.034), (0.030, 0.028)):
        c = m(np.array((0.097, 0.022, z)))
        rings.append(frame_ring(c, m(np.array((1.0, 0.0, 0.0))),
                                m(np.array((0.0, 1.0, 0.0))), nseg, hw, 0.030, 3.2, 0.0))
    idx = loft(isl, rings, weights=lambda i, j, p: B.boot_w(9, side), flip=False,
               face_tag="rubber")
    _cap(isl, idx[0], m(np.array((0.097, 0.022, 0.011))), B.boot_w(9, side), "rubber")
    _cap(isl, idx[-1], m(np.array((0.097, 0.022, 0.030))), B.boot_w(9, side), "rubber")

    # tread ribs on the sole rim
    treads = _res(detail, 9, 6, 2)
    for ti in range(treads):
        t = (ti + 0.5) / treads
        y = 0.040 - t * 0.246
        hw = 0.030 + 0.022 * math.sin(math.pi * min(1.0, max(0.0, (y + 0.10) / 0.20)))
        cx = 0.096 + (0.111 - 0.096) * max(0.0, min(1.0, (0.046 - y) / 0.258))
        ctr = m(np.array((cx, y, 0.003)))
        rings = _box_rings(ctr, m(np.array((1.0, 0.0, 0.0))),
                           m(np.array((0.0, 1.0, 0.0))), 0.0025, hw + 0.002,
                           0.007, 0.3, 8)
        idx = loft(isl, rings, weights=lambda i, j, q: B.boot_w(9, side),
                   flip=False, face_tag="rubber")
        d = m(np.array((0.0, 0.0, 1.0)))
        _cap(isl, idx[0], ctr - d * 0.0025, B.boot_w(9, side), "rubber")
        _cap(isl, idx[1], ctr + d * 0.0025, B.boot_w(9, side), "rubber")
    return isl


def _ankle_guard(geo, detail, side):
    isl = geo.island("ankle_guard_%s" % side, "Armor", "Outfit",
                     A.rect("Armor", "ankle_guard"))
    isl.paint = "armor"
    boots = _boot_rings(side, detail)
    picks = [2, 3, 4]
    if detail < 0.75:
        picks = [2, 4]
    if detail < 0.40:
        picks = [2, 4]
    C = _res(detail, 11, 8, 6)
    ax = np.array((1.0, 0.0, 0.0))
    nrm = _ring_normals([boots[i][1] for i in picks])
    outer, inner = [], []
    # theta 90 is the front of the boot for the left side, 270 for the right
    center = 90.0 if side == "l" else 270.0
    for i, pi in enumerate(picks):
        z, ring, u = boots[pi]
        angs, c = _ring_angles(ring, ax, u)
        ro, ri = [], []
        for j in range(C):
            t = j / (C - 1)
            th = math.radians(center - 58.0 + 116.0 * t)
            p = _ring_sample(ring, angs, th)
            nn = _interp_normal(ring, angs, nrm[i], th)
            ro.append(p + nn * 0.008)
            ri.append(p + nn * 0.002)
        outer.append(ro)
        inner.append(ri)
    _slab(isl, outer, inner, weights=lambda i, j, p: B.boot_w(picks[i], side),
          tag="armor", rim_tag="armor_dark", uv_flip=(side == "r"))
    return isl


def _leg_armour(geo, detail):
    for side in ("l", "r"):
        flip = (side == "r")
        _leg_guard(geo, detail, "knee_guard", "knee_guard",
                   [0.468, 0.505, 0.542], (232.0, 308.0), side, flip, 0.009, 0.014)
        _leg_guard(geo, detail, "shin_guard", "shin_guard",
                   [0.452, 0.415, 0.372, 0.325, 0.278], (238.0, 302.0), side, flip,
                   0.008, 0.013)
        _boot_sole(geo, detail, side)
        _ankle_guard(geo, detail, side)
    return None


# ---------------------------------------------------------------------------
# 10. bracer (left forearm)
# ---------------------------------------------------------------------------
def _bracer(geo, detail):
    isl = geo.island("bracer_l", "Armor", "Outfit", A.rect("Armor", "bracer_l"))
    isl.paint = "armor"
    arm = _arm_rings("l", detail)
    picked = []
    for sd in (0.360, 0.420, 0.470, 0.510):
        best = min(arm, key=lambda r: abs(r[0] - sd))
        if all(abs(best[0] - p[0]) > 1e-6 for p in picked):
            picked.append(best)
    C = _res(detail, 13, 9, 5)
    nrm = _ring_normals([r for (_, r) in picked])
    outer, inner = [], []
    for i, (sd, ring) in enumerate(picked):
        angs, c = _ring_angles(ring, ARM_AX_L, ARM_AY_L)
        ro, ri = [], []
        for j in range(C):
            u = j / (C - 1)
            th = math.radians(270.0 - 58.0 + 116.0 * u)
            p = _ring_sample(ring, angs, th)
            nn = _interp_normal(ring, angs, nrm[i], th)
            ro.append(p + nn * (0.006 + 0.003 * math.sin(math.pi * u)))
            ri.append(p + nn * 0.001)
        outer.append(ro)
        inner.append(ri)
    _slab(isl, outer, inner, weights=lambda i, j, p: B.arm_w(picked[i][0], "l"),
          tag="armor", rim_tag="armor_dark")

    # strap ridges across the bracer
    for (si, thc) in enumerate((228.0, 312.0) if detail >= 0.75 else
                                 ((270.0,) if detail >= 0.40 else ())):
        pts = []
        for i, (sd, ring) in enumerate(picked):
            angs, c = _ring_angles(ring, ARM_AX_L, ARM_AY_L)
            row = []
            for th in (thc - 4.0, thc, thc + 4.0):
                a = math.radians(th)
                row.append((_ring_sample(ring, angs, a),
                            _interp_normal(ring, angs, nrm[i], a)))
            pts.append(row)
        _patch(isl, pts, weights=lambda i, j, p: B.arm_w(picked[i][0], "l"),
               off_in=0.003, off_out=0.010)
    return isl


# ---------------------------------------------------------------------------
# 11. back cable
# ---------------------------------------------------------------------------
def _cable(geo, detail):
    isl = geo.island("cable", "Suit", "Outfit", A.rect("Suit", "cable"))
    isl.paint = "cable"
    pts = [np.array(S.CABLE1), np.array(S.CABLE2), np.array(S.CABLE3),
           np.array(S.CABLE4)]

    def cr(p0, p1, p2, p3, t):
        t2 = t * t
        t3 = t2 * t
        return 0.5 * ((2 * p1) + (-p0 + p2) * t +
                      (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 +
                      (-p0 + 3 * p1 - 3 * p2 + p3) * t3)

    ext = [pts[0] + (pts[0] - pts[1])] + pts + [pts[-1] + (pts[-1] - pts[-2])]
    segs = _res(detail, 5, 3, 2)
    samples = []
    for s in range(3):
        for t in range(segs):
            samples.append(cr(ext[s], ext[s + 1], ext[s + 2], ext[s + 3],
                              t / float(segs)))
    samples.append(pts[-1])
    # a slight bow so the cable does not read as a rigid rod
    bow = []
    for i, p in enumerate(samples):
        u = i / float(len(samples) - 1)
        bow.append(p + np.array((0.014 * math.sin(math.pi * u), -0.004 * math.sin(math.pi * u), 0.0)))
    samples = bow
    nside = 6
    r = 0.0058
    rings = []
    for i, p in enumerate(samples):
        if i == 0:
            tang = samples[1] - samples[0]
        elif i == len(samples) - 1:
            tang = samples[-1] - samples[-2]
        else:
            tang = samples[i + 1] - samples[i - 1]
        tang = norm(tang)
        ax = norm(np.cross(np.array((0.0, 1.0, 0.0)), tang))
        ay = norm(np.cross(tang, ax))
        rings.append(frame_ring(p, ax, ay, nside, r, r, 2.0, 0.0))

    def w(i, j, p):
        u = i / float(len(samples) - 1)
        if u < 1.0 / 3.0:
            t = u * 3.0
            return blend_w({"spine_03": 0.55, "cable_01": 0.45}, {"cable_01": 1.0},
                           smoothstep(0.0, 0.55, t))
        if u < 2.0 / 3.0:
            t = (u - 1.0 / 3.0) * 3.0
            return blend_w({"cable_01": 1.0}, {"cable_02": 1.0},
                           smoothstep(0.0, 1.0, t))
        t = (u - 2.0 / 3.0) * 3.0
        return blend_w({"cable_02": 1.0}, {"cable_03": 1.0}, smoothstep(0.0, 1.0, t))

    _tube(isl, rings, weights=lambda i, j, p: w(i, j, p), tag="cable",
          cap_start=True, cap_end=True)
    return isl


# ---------------------------------------------------------------------------
# cyber arm helpers
# ---------------------------------------------------------------------------
FOREARM_PROFILE = [
    # sd, dorsal radius, ulnar radius
    (0.280, 0.036, 0.041),
    (0.300, 0.039, 0.045),
    (0.340, 0.040, 0.047),
    (0.380, 0.039, 0.048),
    (0.420, 0.037, 0.047),
    (0.460, 0.035, 0.045),
    (0.500, 0.033, 0.043),
    (0.535, 0.031, 0.040),
]
FOREARM_EXP = 2.4


def _forearm_ring(sd):
    prof = FOREARM_PROFILE
    rd, ru = prof[-1][1], prof[-1][2]
    for i in range(len(prof) - 1):
        if prof[i][0] <= sd <= prof[i + 1][0]:
            t = (sd - prof[i][0]) / (prof[i + 1][0] - prof[i][0])
            rd = prof[i][1] + (prof[i + 1][1] - prof[i][1]) * t
            ru = prof[i][2] + (prof[i + 1][2] - prof[i][2]) * t
            break
    c = np.array(S.ELBOW_R) + E_R * (sd - 0.280)
    return c, rd, ru


def _forearm_ring_pts(sd, n):
    c, rd, ru = _forearm_ring(sd)
    return frame_ring(c, D_R, U_R, n, rd, ru, FOREARM_EXP, 0.0)


def _forearm_normal(sd, theta):
    """Surface point and outward normal of the forearm housing at an angle."""
    c, rd, ru = _forearm_ring(sd)
    E = FOREARM_EXP
    ct, st = math.cos(theta), math.sin(theta)
    px = rd * math.copysign(abs(ct) ** (2.0 / E), ct)
    py = ru * math.copysign(abs(st) ** (2.0 / E), st)
    p = c + D_R * px + U_R * py
    nx = math.copysign(abs(ct) ** (E - 1.0), ct) / rd
    ny = math.copysign(abs(st) ** (E - 1.0), st) / ru
    return p, norm(D_R * nx + U_R * ny)


# ---------------------------------------------------------------------------
# 12. cyber elbow
# ---------------------------------------------------------------------------
def _cyber_elbow(geo, detail):
    isl = geo.island("cyber_elbow", "Armor", "CyberArm",
                     A.rect("Armor", "cyber_elbow"))
    isl.paint = "armor"
    nseg = _res(detail, 20, 15, 10)

    # upper shell: plugs the open sleeve cuff and flares into the joint
    base = [(0.262, 0.0374), (0.270, 0.0382), (0.278, 0.0405), (0.286, 0.0428)]
    if detail < 0.75:
        prof = [base[0], base[2]]
    elif detail < 0.40:
        prof = [base[1], base[3]]
    else:
        prof = base
    rings = []
    for (sd, r) in prof:
        c = np.array(S.ELBOW_R) + E_R * (sd - 0.280)
        rings.append(frame_ring(c, D_R, U_R, nseg, r, r, 2.2, 0.0))
    idx = loft(isl, rings, weights=lambda i, j, p: {"upperarm_r": 1.0},
               flip=False, face_tag="armor")
    _cap(isl, idx[0], np.array(S.ELBOW_R) + E_R * (prof[0][0] - 0.280),
         {"upperarm_r": 1.0}, "armor_dark")

    # hard clamp band over the cuff
    c = np.array(S.ELBOW_R) + E_R * (0.266 - 0.280)
    clamp = [frame_ring(c + E_R * t, D_R, U_R, nseg, r, r, 2.2, 0.0)
             for t, r in ((-0.004, 0.0404), (0.004, 0.0404))]
    idx = loft(isl, clamp, weights=lambda i, j, p: {"upperarm_r": 1.0},
               flip=False, face_tag="metal")
    _cap(isl, idx[0], c - E_R * 0.004, {"upperarm_r": 1.0}, "metal")
    _cap(isl, idx[1], c + E_R * 0.004, {"upperarm_r": 1.0}, "metal")

    # hinge drum (axis along the dorsal, radius covers the joint)
    drum_r = 0.0445
    drum_l = 0.050
    rings = []
    for t, r in ((-drum_l, drum_r), (-drum_l * 0.55, drum_r + 0.004),
                 (drum_l * 0.55, drum_r + 0.004), (drum_l, drum_r)):
        rings.append(frame_ring(np.array(S.ELBOW_R) + D_R * t, U_R, E_R, nseg, r, r,
                                2.0, 0.0))
    idx = loft(isl, rings, weights=lambda i, j, p: {"lowerarm_r": 1.0},
               flip=False, face_tag="metal")
    _cap(isl, idx[0], np.array(S.ELBOW_R) - D_R * drum_l, {"lowerarm_r": 1.0}, "metal")
    _cap(isl, idx[1], np.array(S.ELBOW_R) + D_R * drum_l, {"lowerarm_r": 1.0}, "metal")

    # raised bosses on the hinge caps (a flat disc reads as a hole)
    for s in (-1.0, 1.0):
        c = np.array(S.ELBOW_R) + D_R * (s * (drum_l + 0.002))
        rings = [frame_ring(c + D_R * (s * t), U_R, E_R, nseg, r, r, 2.0, 0.0)
                 for t, r in ((0.0, 0.026), (0.004, 0.022), (0.007, 0.013))]
        idx = loft(isl, rings, weights=lambda i, j, p: {"lowerarm_r": 1.0},
                   flip=False, face_tag="metal")
        _cap(isl, idx[-1], c + D_R * (s * 0.007), {"lowerarm_r": 1.0}, "metal")

    # hinge bolts
    for s in ((-1.0, 1.0) if detail >= 0.40 else ()):
        c = np.array(S.ELBOW_R) + D_R * (s * (drum_l + 0.003))
        rings = [frame_ring(c + D_R * (s * t), U_R, E_R, nseg, r, r, 2.0, 0.0)
                 for t, r in ((0.0, 0.012), (0.005, 0.009))]
        idx = loft(isl, rings, weights=lambda i, j, p: {"lowerarm_r": 1.0},
                   flip=False, face_tag="metal")
        _cap(isl, idx[-1], c + D_R * (s * 0.005), {"lowerarm_r": 1.0}, "metal")
    return isl


# ---------------------------------------------------------------------------
# 13. cyber forearm housing + blade rail
# ---------------------------------------------------------------------------
def _cyber_forearm(geo, detail):
    isl = geo.island("cyber_forearm", "Armor", "CyberArm",
                     A.rect("Armor", "cyber_forearm"))
    isl.paint = "armor"
    nseg = _res(detail, 26, 18, 14)
    sds = [p[0] for p in FOREARM_PROFILE]
    if detail < 0.75:
        sds = [0.280, 0.340, 0.420, 0.500, 0.535]
    if detail < 0.40:
        sds = [0.280, 0.400, 0.535]
    rings = [_forearm_ring_pts(sd, nseg) for sd in sds]
    idx = loft(isl, rings, weights=lambda i, j, p: {"lowerarm_r": 1.0},
               flip=False, face_tag="armor")
    _cap(isl, idx[0], np.array(S.ELBOW_R), {"lowerarm_r": 1.0}, "armor_dark")
    _cap(isl, idx[-1], np.array(S.ELBOW_R) + E_R * (sds[-1] - 0.280),
         {"lowerarm_r": 1.0}, "armor_dark")

    # cell bay: a low cradle on the dorsal side the power cell seats in
    bay_sds = [0.360, 0.390, 0.420, 0.450]
    if detail < 0.75:
        bay_sds = [0.360, 0.420]
    if detail < 0.40:
        bay_sds = [0.360, 0.450]
    bcol = _res(detail, 7, 5, 4)
    outer, inner = [], []
    for i, sd in enumerate(bay_sds):
        ro, ri = [], []
        for j in range(bcol):
            u = j / (bcol - 1)
            th = math.radians(-34.0 + 68.0 * u)
            p, nn = _forearm_normal(sd, th)
            lift = 0.005 + 0.005 * math.cos(math.pi * u)
            ro.append(p + nn * lift)
            ri.append(p + nn * 0.0005)
        outer.append(ro)
        inner.append(ri)
    _slab(isl, outer, inner, weights=lambda i, j, p: {"lowerarm_r": 1.0},
          tag="metal", rim_tag="armor_dark")

    # longitudinal ribs on the housing
    for thc in (118.0, 242.0):
        pts = []
        for sd in sds:
            row = []
            for th in (thc - 5.0, thc, thc + 5.0):
                p, nn = _forearm_normal(sd, math.radians(th))
                row.append((p, nn))
            pts.append(row)
        _patch(isl, pts, weights=lambda i, j, p: {"lowerarm_r": 1.0},
               off_in=0.001, off_out=0.006, tag="metal", rim_tag="armor_dark")
    return isl


def _blade_housing(geo, detail):
    isl = geo.island("blade_housing", "Armor", "CyberArm",
                     A.rect("Armor", "blade_housing"))
    isl.paint = "armor"
    nseg = _res(detail, 16, 12, 9)
    sds = [0.292, 0.330, 0.380, 0.430, 0.480, 0.520]
    if detail < 0.75:
        sds = [0.292, 0.360, 0.430, 0.520]
    if detail < 0.40:
        sds = [0.292, 0.430, 0.520]
    outer, inner = [], []
    for i, sd in enumerate(sds):
        ro, ri = [], []
        for j in range(nseg):
            u = j / (nseg - 1)
            th = math.radians(50.0 + 80.0 * u)
            p, nn = _forearm_normal(sd, th)
            ro.append(p + nn * 0.013)
            ri.append(p + nn * 0.001)
        outer.append(ro)
        inner.append(ri)
    _slab(isl, outer, inner, weights=lambda i, j, p: {"lowerarm_r": 1.0},
          tag="armor", rim_tag="metal")
    return isl


# ---------------------------------------------------------------------------
# 14. cyber wrist + palm
# ---------------------------------------------------------------------------
def _cyber_wrist(geo, detail):
    isl = geo.island("cyber_wrist", "Armor", "CyberArm",
                     A.rect("Armor", "cyber_wrist"))
    isl.paint = "armor"
    nseg = _res(detail, 20, 15, 10)
    rings = []
    for t, rr, ru in ((-0.030, 0.035, 0.038), (-0.016, 0.037, 0.041),
                      (0.006, 0.036, 0.038), (0.020, 0.036, 0.028)):
        rings.append(frame_ring(np.array(S.WRIST_R) + D_R * t, U_R, E_R, nseg, rr, ru,
                                2.2, 0.0))
    idx = loft(isl, rings, weights=lambda i, j, p: {"lowerarm_r": 1.0},
               flip=False, face_tag="metal")
    _cap(isl, idx[0], np.array(S.WRIST_R) - D_R * 0.030, {"lowerarm_r": 1.0}, "metal")

    # wrist collar band
    c = np.array(S.WRIST_R) + D_R * 0.020
    if detail < 0.40:
        return isl
    rings = [frame_ring(c + D_R * t, U_R, E_R, nseg, r, r, 2.2, 0.0)
             for t, r in ((-0.004, 0.030), (0.004, 0.030))]
    idx = loft(isl, rings, weights=lambda i, j, p: {"lowerarm_r": 1.0},
               flip=False, face_tag="metal")
    _cap(isl, idx[0], c - D_R * 0.004, {"lowerarm_r": 1.0}, "metal")
    _cap(isl, idx[1], c + D_R * 0.004, {"lowerarm_r": 1.0}, "metal")
    return isl


def _cyber_palm(geo, detail):
    isl = geo.island("cyber_palm", "Armor", "CyberArm",
                     A.rect("Armor", "cyber_palm"))
    isl.paint = "metal"
    nseg = _res(detail, 24, 16, 12)
    base = [(0.004, 0.026, 0.017), (0.030, 0.031, 0.018), (0.058, 0.038, 0.016),
            (0.082, 0.041, 0.014), (0.096, 0.041, 0.012)]
    if detail < 0.75:
        rows = [base[0], base[2], base[4]]
    elif detail < 0.40:
        rows = [base[0], base[4]]
    else:
        rows = base
    rings = []
    for (s, w, t) in rows:
        c = np.array(S.WRIST_R) + HY_R * s + HX_R * 0.002
        rings.append(frame_ring(c, HX_R, HZ_R, nseg, w, t, 2.8, 0.0))
    idx = loft(isl, rings, weights=lambda i, j, p: {"hand_r": 1.0}, flip=False,
               face_tag="metal")
    _cap(isl, idx[-1], np.array(S.WRIST_R) + HY_R * rows[-1][0], {"hand_r": 1.0},
         "metal")
    return isl


# ---------------------------------------------------------------------------
# 15. cyber fingers
# ---------------------------------------------------------------------------
def _cyber_finger(geo, detail):
    isl = geo.island("cyber_finger", "Armor", "CyberArm",
                     A.rect("Armor", "cyber_finger"))
    isl.paint = "metal"
    nseg = _res(detail, 10, 7, 4)
    for fi, name in enumerate(FINGER_ORDER):
        chain = [np.array(p) for p in S.finger_chain(name, "r")]
        base_w = 0.0165 if name == "thumb" else 0.0140
        for k in range(3):
            p0, p1 = chain[k], chain[k + 1]
            d = norm(p1 - p0)
            length = float(np.linalg.norm(p1 - p0))
            rad = norm(HX_R - d * float(np.dot(HX_R, d)))
            dor = norm(np.cross(d, rad))
            if float(np.dot(dor, HZ_R)) < 0:
                dor = -dor
            r0 = base_w * (1.0 - 0.07 * k)
            r1 = base_w * (1.0 - 0.07 * (k + 1))
            bone = "%s_0%d_r" % (name, k + 1)
            prev = bone if k == 0 else "%s_0%d_r" % (name, k)
            steps = _res(detail, 4, 3, 2)
            seg_rings = []
            for s in range(steps + 1):
                t = s / float(steps)
                c = p0 + d * (length * t) + d * 0.0035 - d * 0.009
                rr = r0 + (r1 - r0) * t
                seg_rings.append(frame_ring(c, rad, dor, nseg, rr, rr * 0.88, 2.0, 0.0))
            idx = loft(isl, seg_rings, weights=lambda i, j, p, b=bone: {b: 1.0},
                       flip=False, face_tag="metal")
            _cap(isl, idx[0], p0 - d * 0.009, {bone: 1.0}, "metal")
            kring = []
            for t, rr in ((-0.007, r1 * 1.22), (0.007, r1 * 1.22)):
                kring.append(frame_ring(p1 + d * t, rad, dor, nseg, rr, rr * 0.92, 2.0, 0.0))
            kidx = loft(isl, kring,
                        weights=lambda i, j, p, b=bone, a=prev:
                        blend_w({a: 1.0}, {b: 1.0}, 0.5) if i == 0 else {b: 1.0},
                        flip=False, face_tag="armor_dark")
            _cap(isl, kidx[0], p1 - d * 0.006,
                 blend_w({prev: 1.0}, {bone: 1.0}, 0.5), "armor_dark")
    return isl


# ---------------------------------------------------------------------------
# 16. wrist emitter
# ---------------------------------------------------------------------------
def _emitter(geo, detail):
    isl = geo.island("emitter", "Armor", "CyberArm", A.rect("Armor", "emitter"))
    isl.paint = "metal"
    nseg = _res(detail, 16, 12, 9)
    muzzle = np.array(S.MUZZLE_POS)
    rings = []
    for t, r in ((-0.036, 0.012), (-0.014, 0.016), (0.002, 0.016), (0.010, 0.013)):
        rings.append(frame_ring(muzzle + E_R * t, D_R, U_R, nseg, r, r, 2.0, 0.0))
    idx = loft(isl, rings, weights=lambda i, j, p: {"lowerarm_r": 1.0},
               flip=False, face_tag="metal")
    _cap(isl, idx[0], muzzle - E_R * 0.036, {"lowerarm_r": 1.0}, "metal")
    lens = [frame_ring(muzzle + E_R * t, D_R, U_R, nseg, r, r, 2.0, 0.0)
            for t, r in ((0.010, 0.012), (0.013, 0.010))]
    lidx = loft(isl, lens, weights=lambda i, j, p: {"lowerarm_r": 1.0},
                flip=False, face_tag="glass",
                paints=lambda i, j, p: {"emis": 1.0})
    _cap(isl, lidx[-1], muzzle + E_R * 0.013, {"lowerarm_r": 1.0}, "glass",
         {"emis": 1.0})
    # mount block tying the emitter to the wrist
    base = np.array(S.WRIST_R) + D_R * 0.030
    mr = _box_rings(base + E_R * 0.004, D_R, U_R, 0.012, 0.012, 0.020, 0.3, 6)
    midx = loft(isl, mr, weights=lambda i, j, p: {"lowerarm_r": 1.0}, flip=False,
                face_tag="metal")
    d = norm(np.cross(D_R, U_R))
    _cap(isl, midx[0], base + E_R * 0.004 - d * 0.012, {"lowerarm_r": 1.0}, "metal")
    _cap(isl, midx[1], base + E_R * 0.004 + d * 0.012, {"lowerarm_r": 1.0}, "metal")

    # heat shroud fins around the barrel
    nfin = _res(detail, 5, 3, 1)
    for fi in range(nfin):
        a = 2.0 * math.pi * fi / nfin
        rad = norm(D_R * math.cos(a) + U_R * math.sin(a))
        tan = norm(np.cross(E_R, rad))
        c = muzzle - E_R * 0.020 + rad * 0.014
        rings = _box_rings(c, E_R, tan, 0.011, 0.004, 0.009, 0.3, 6)
        idx = loft(isl, rings, weights=lambda i, j, q: {"lowerarm_r": 1.0},
                   flip=False, face_tag="metal")
        dd = norm(np.cross(E_R, tan))
        _cap(isl, idx[0], c - dd * 0.011, {"lowerarm_r": 1.0}, "metal")
        _cap(isl, idx[1], c + dd * 0.011, {"lowerarm_r": 1.0}, "metal")
    return isl


# ---------------------------------------------------------------------------
# 17. retracted forearm blade
# ---------------------------------------------------------------------------
def _blade_w(p):
    """First half of the blade follows blade_01, the tip half blade_02."""
    head = np.array(S.BLADE_HEAD)
    tip = np.array(S.BLADE_TIP)
    t = float(np.dot(np.asarray(p) - head, norm(tip - head))) / S.BLADE_LEN
    t = min(1.0, max(0.0, t))
    if t < 0.5:
        k = t / 0.5
        return blend_w({"blade_01": 1.0}, {"blade_02": 1.0}, smoothstep(0.0, 1.0, k))
    return {"blade_02": 1.0}


def _blade(geo, detail):
    isl = geo.island("blade", "Armor", "CyberArm", A.rect("Armor", "blade"))
    isl.paint = "blade"
    head = np.array(S.BLADE_HEAD)
    tip = np.array(S.BLADE_TIP)
    d = norm(tip - head)
    side = norm(np.cross(d, D_R))
    base = [(0.000, 0.026, 0.005), (0.120, 0.026, 0.005), (0.600, 0.022, 0.0045),
            (0.860, 0.017, 0.0035), (0.960, 0.010, 0.002), (1.000, 0.004, 0.001)]
    if detail < 0.75:
        prof = [base[0], base[2], base[4], base[5]]
    elif detail < 0.40:
        prof = [base[0], base[3], base[5]]
    else:
        prof = base
    rings = []
    for (t, w, h) in prof:
        c = head + d * (S.BLADE_LEN * t)
        rings.append(frame_ring(c, D_R, side, 4, w * 0.5, h * 0.5, 3.0, 0.0))
    idx = loft(isl, rings, weights=lambda i, j, p: _blade_w(p), flip=False,
               face_tag="blade")
    _cap(isl, idx[0], head, {"blade_01": 1.0}, "blade")
    return isl


# ---------------------------------------------------------------------------
# 18. props
# ---------------------------------------------------------------------------
def _prop_cell(geo, detail):
    isl = geo.island("cell", "Armor", "PropCell", A.rect("Armor", "cell"))
    isl.paint = "metal"
    nseg = _res(detail, 10, 7, 4)
    c = np.array(S.CELL_POS)
    half_len = 0.034
    rings = []
    for t, hw, hh in ((-half_len, 0.012, 0.016), (-half_len + 0.006, 0.013, 0.018),
                      (half_len - 0.006, 0.013, 0.018), (half_len, 0.011, 0.015)):
        rings.append(frame_ring(c + E_R * t, D_R, U_R, nseg, hw, hh, 3.0, 0.0))
    idx = loft(isl, rings, weights=lambda i, j, p: {"prop_cell": 1.0}, flip=False,
               face_tag="metal")
    _cap(isl, idx[0], c - E_R * half_len, {"prop_cell": 1.0}, "metal")
    _cap(isl, idx[1], c + E_R * half_len, {"prop_cell": 1.0}, "metal")
    # emissive indicator strip on the outer face
    strip = [frame_ring(c + D_R * (0.0125 + 0.0015 * s), D_R, U_R, 4,
                        0.004, 0.008, 4.0, math.radians(45))
             for s in (0, 1)]
    sidx = loft(isl, strip, weights=lambda i, j, p: {"prop_cell": 1.0}, flip=False,
                face_tag="glass", paints=lambda i, j, p: {"emis": 1.0})

    # cooling ribs on the cell
    for t in ((-0.018, 0.000, 0.018) if detail >= 0.75 else
              ((-0.014, 0.014) if detail >= 0.40 else (0.0,))):
        rc = c + E_R * t + D_R * 0.0128
        rings = _box_rings(rc, E_R, U_R, 0.0022, 0.0035, 0.013, 0.3, 6)
        idx = loft(isl, rings, weights=lambda i, j, q: {"prop_cell": 1.0},
                   flip=False, face_tag="metal")
        dd = norm(np.cross(E_R, U_R))
        _cap(isl, idx[0], rc - dd * 0.0022, {"prop_cell": 1.0}, "metal")
        _cap(isl, idx[1], rc + dd * 0.0022, {"prop_cell": 1.0}, "metal")
    return isl


def _prop_beacon(geo, detail):
    isl = geo.island("beacon", "Armor", "PropBeacon", A.rect("Armor", "beacon"))
    isl.paint = "metal"
    nseg = _res(detail, 16, 12, 9)
    dock = np.array(S.BEACON_DOCK)
    base = dock + np.array((0.0, 0.0, 0.004))
    up = np.array((0.0, 0.0, 1.0))
    out = norm(np.array((1.0, 0.10, 0.0)))
    side = norm(np.cross(out, up))
    rings = []
    for t, r in ((0.000, 0.016), (0.008, 0.021), (0.020, 0.026), (0.044, 0.026),
                 (0.058, 0.020), (0.066, 0.010)):
        rings.append(frame_ring(base + up * t, out, side, nseg, r, r * 0.92, 3.0, 0.0))
    idx = loft(isl, rings, weights=lambda i, j, p: {"prop_beacon": 1.0}, flip=False,
               face_tag="metal")
    _cap(isl, idx[0], base, {"prop_beacon": 1.0}, "metal")
    lens = [frame_ring(base + up * (0.079 + 0.002 * s), out, side, nseg,
                       0.009 - 0.002 * s, 0.009 - 0.002 * s, 2.0, 0.0)
            for s in (0, 1)]
    lidx = loft(isl, lens, weights=lambda i, j, p: {"prop_beacon": 1.0},
                flip=False, face_tag="glass", paints=lambda i, j, p: {"emis": 1.0})
    _cap(isl, lidx[-1], base + up * 0.081, {"prop_beacon": 1.0}, "glass",
         {"emis": 1.0})

    # stabiliser fins (outside the hull so they read in silhouette)
    nfin = _res(detail, 4, 3, 1)
    for fi in range(nfin):
        a = 2.0 * math.pi * fi / nfin + 0.5
        rad = norm(out * math.cos(a) + side * math.sin(a))
        tan = norm(np.cross(up, rad))
        c = base + up * 0.026 + rad * 0.030
        rings = _box_rings(c, up, tan, 0.013, 0.004, 0.011, 0.3, 6)
        idx = loft(isl, rings, weights=lambda i, j, q: {"prop_beacon": 1.0},
                   flip=False, face_tag="metal")
        dd = norm(np.cross(up, tan))
        _cap(isl, idx[0], c - dd * 0.013, {"prop_beacon": 1.0}, "metal")
        _cap(isl, idx[1], c + dd * 0.013, {"prop_beacon": 1.0}, "metal")

    # forward lamp
    fwd = np.array((0.0, -1.0, 0.0))
    lamp_c = base + up * 0.030 + fwd * 0.028
    lamp = [frame_ring(lamp_c + fwd * t, out, up, nseg, r, r, 2.0, 0.0)
            for t, r in ((0.0, 0.014), (0.009, 0.011))]
    lidx = loft(isl, lamp, weights=lambda i, j, p: {"prop_beacon": 1.0},
                flip=False, face_tag="glass", paints=lambda i, j, p: {"emis": 1.0})
    _cap(isl, lidx[-1], lamp_c + fwd * 0.009, {"prop_beacon": 1.0}, "glass",
         {"emis": 1.0})
    return isl


# ---------------------------------------------------------------------------
# assembly
# ---------------------------------------------------------------------------
def build_outfit(geo, detail=1.0):
    """Append the outfit, the mechanical right arm and the two props."""
    _chest_plate(geo, detail)
    _back_unit(geo, detail)
    _pauldron(geo, detail)
    _collar(geo, detail)
    _belt(geo, detail)
    _hip_plates(geo, detail)
    _thigh_strap(geo, detail)
    _beacon_dock(geo, detail)
    _leg_armour(geo, detail)
    _bracer(geo, detail)
    _cable(geo, detail)
    _cyber_elbow(geo, detail)
    _cyber_forearm(geo, detail)
    _blade_housing(geo, detail)
    _cyber_wrist(geo, detail)
    _cyber_palm(geo, detail)
    _cyber_finger(geo, detail)
    _emitter(geo, detail)
    _blade(geo, detail)
    _prop_cell(geo, detail)
    _prop_beacon(geo, detail)
    for i in range(len(geo.weights)):
        geo.weights[i] = normalize_weights(geo.weights[i], 8)
    return geo
