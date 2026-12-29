"""Clothing hardware, armour, cybernetic right forearm and hand, emitter, cell, blade, beacon, boots."""
import math
from mathutils import Vector, Matrix

from mg_params import J, V, MAT, FINGERS, hand_frame
from mg_skeleton import finger_chain, mx, forearm_frame, emitter_frame, blade_frame, beacon_frame
from mg_meshlib import (Mesh, Rect, loft, fan_cap, dome_cap, slab, rounded_box, cylinder, ellipsoid, ring_at,
                        superellipse, frame_from, centroid, mix_weights, normalize_weights, smoothstep)
from mg_body import torso_point, torso_normal, torso_weights, LEG, catmull, leg_bumps, gauss, UV_SUIT, arm_point, arm_path, ARM

ARMOR, ACCENT, SUIT = MAT["M_Armor"], MAT["M_Accent"], MAT["M_Suit"]


def slot(c, r, w=1, h=1, pad=0.004):
    """Armour atlas slot on an 8x8 grid."""
    return Rect(c / 8 + pad, r / 8 + pad, (c + w) / 8 - pad, (r + h) / 8 - pad)


UV = dict(chest=slot(0, 0, 2, 2), back=slot(2, 0, 2, 2), collar=slot(4, 0, 4, 1), belt=slot(4, 1, 4, 1),
          pauldron=slot(0, 2, 2, 2), pauldron2=slot(2, 2, 2, 2), shin_l=slot(4, 2, 1, 2), shin_r=slot(5, 2, 1, 2),
          knee_l=slot(6, 2), knee_r=slot(7, 2), thigh=slot(6, 3, 2, 1), elbow=slot(0, 4, 2, 1),
          fore_up=slot(2, 4, 2, 1), fore_lo=slot(4, 4, 2, 1), core=slot(6, 4, 2, 1), wrist=slot(0, 5, 2, 1),
          palm=slot(2, 5, 2, 1), emitter=slot(4, 5, 2, 1), barrel=slot(6, 5), cell=slot(7, 5),
          blade=slot(0, 6, 4, 1), hinge=slot(4, 6), beacon=slot(5, 6), dock=slot(6, 6), pouch=slot(7, 6),
          fingers=slot(0, 7, 4, 1), thumb=slot(4, 7), band=slot(5, 7, 2, 1), pouch2=slot(7, 7),
          strap=slot(6, 6, 1, 1))

# accent atlas: two icon squares on top, plain trim below
ICON_SHOULDER = Rect(0.02, 0.52, 0.48, 0.98)
ICON_CHEST = Rect(0.52, 0.52, 0.98, 0.98)


def trim(i):
    return Rect(0.02 + (i % 4) * 0.245, 0.02 + (i // 4) * 0.12, 0.02 + (i % 4) * 0.245 + 0.22,
                0.02 + (i // 4) * 0.12 + 0.10)


def lodi(cfg):
    return 0 if cfg["ring_scale"] >= 1.0 else (1 if cfg["ring_scale"] >= 0.6 else 2)


def n_of(cfg, a, b, c):
    return (a, b, c)[lodi(cfg)]


# ---------------------------------------------------------------- surface helpers
def leg_point(side, z, ang, offset=0.0):
    sign = 1 if side == "l" else -1
    cx = catmull(LEG, z, 1) * sign
    cy = catmull(LEG, z, 2)
    rx = catmull(LEG, z, 3)
    ry = catmull(LEG, z, 4)
    # ang: 0 = front (-Y), +90 = outward
    dx = math.sin(ang) * sign
    dy = -math.cos(ang)
    r = 1.0 / math.sqrt((dx / rx) ** 2 + (dy / ry) ** 2) + leg_bumps(side, z, dx, dy) + offset
    return Vector((cx + dx * r, cy + dy * r, z))


def grid_plate(M, rows, cols, fn, normal_fn, thick, rect, mat, w, round_edge=True, smooth=True, weights=None,
               **tags):
    """fn(u,v) -> surface point; builds a slab with softened rim."""
    grid = [[fn(j / (cols - 1), i / (rows - 1)) for j in range(cols)] for i in range(rows)]
    nrms = [[normal_fn(j / (cols - 1), i / (rows - 1)) for j in range(cols)] for i in range(rows)]
    outer, inner = slab(M, grid, nrms, thick, rect, mat, "gear", w=w, smooth=smooth, weights=weights, **tags)
    if round_edge:
        for i in range(rows):
            for j in range(cols):
                if i in (0, rows - 1) or j in (0, cols - 1):
                    M.co[outer[i][j]] -= nrms[i][j] * thick * 0.42
    return outer


def torso_patch(M, cfg, zfn, phifn, rows, cols, lift, thick, rect, mat, w, soft=False, **kw):
    """Plate hugging the torso. zfn(u,v), phifn(u,v) describe the outline.

    soft=True gives the piece the skin weights of the suit underneath (a flexible patch)."""
    if soft:
        kw["weights"] = [[torso_weights(torso_point(zfn(j / (cols - 1), i / (rows - 1)),
                                                    phifn(j / (cols - 1), i / (rows - 1))))
                          for j in range(cols)] for i in range(rows)]

    def fn(u, v):
        return torso_point(zfn(u, v), phifn(u, v), lift)

    def nf(u, v):
        return torso_normal(zfn(u, v), phifn(u, v))

    return grid_plate(M, rows, cols, fn, nf, thick, rect, mat, w, **kw)


def band(M, cfg, zlo, zhi, lift, thick, rect, w, mat=ARMOR, seg=None, phi0=0.0, phi1=2 * math.pi, nz=2):
    seg = seg or n_of(cfg, 40, 24, 16)
    closed = abs((phi1 - phi0) - 2 * math.pi) < 1e-6
    cols = seg if closed else seg + 1
    grid, nrms = [], []
    for i in range(nz + 1):
        z = zlo + (zhi - zlo) * i / nz
        row, nr = [], []
        for j in range(cols):
            phi = phi0 + (phi1 - phi0) * j / seg
            p = torso_point(z, phi, lift)
            row.append(p)
            nr.append(torso_normal(z, phi))
        grid.append(row)
        nrms.append(nr)
    outer, inner = slab(M, grid, nrms, thick, rect, mat, "gear", w=w, closed_u=closed, smooth=True)
    for j in range(cols):
        for i in (0, nz):
            M.co[outer[i][j]] -= nrms[i][j] * thick * 0.4
    return outer


def torus(M, center, axis, major_x, major_y, minor, nu, nv, rect, mat, w, up=(0, 0, 1), flat=1.0):
    x, y, a = frame_from(axis, up)
    rings = []
    for i in range(nu):
        t = 2 * math.pi * i / nu
        rd = Vector(x) * (math.cos(t) * major_x) + Vector(y) * (math.sin(t) * major_y)
        rdn = rd.normalized()
        ring = []
        for j in range(nv):
            p = 2 * math.pi * j / nv
            ring.append(M.v(Vector(center) + rd + rdn * (minor * math.cos(p)) + a * (minor * flat * math.sin(p)), w))
        rings.append(ring)
    for i in range(nu):
        i1 = (i + 1) % nu
        for j in range(nv):
            j1 = (j + 1) % nv
            uv = [rect.at(i / nu, j / nv), rect.at((i + 1) / nu, j / nv), rect.at((i + 1) / nu, (j + 1) / nv),
                  rect.at(i / nu, (j + 1) / nv)]
            M.f([rings[i][j], rings[i1][j], rings[i1][j1], rings[i][j1]], uv, mat, "gear")


# ---------------------------------------------------------------- boots
BOOT_FOOT = [
    # y offset from ankle, half width, top z, x centre (relative to ankle x), bottom z
    (0.058, 0.018, 0.070, 0.000, 0.012),
    (0.050, 0.032, 0.102, 0.000, 0.000),
    (0.030, 0.043, 0.128, 0.000, 0.000),
    (0.000, 0.046, 0.138, 0.000, 0.000),
    (-0.035, 0.047, 0.115, 0.001, 0.003),
    (-0.075, 0.049, 0.086, 0.002, 0.004),
    (-0.128, 0.051, 0.066, 0.003, 0.000),
    (-0.165, 0.048, 0.055, 0.004, 0.001),
    (-0.198, 0.040, 0.046, 0.004, 0.005),
    (-0.214, 0.026, 0.034, 0.004, 0.011),
]


def build_boot(M, cfg, side):
    sign = 1 if side == "l" else -1
    rect = UV_SUIT["boot_" + side]
    ank = mx(J["foot"], side)
    ball = mx(J["ball"], side)
    n = n_of(cfg, 24, 16, 10)

    def fw(p):
        k = smoothstep(ball.y + 0.022, ball.y - 0.020, p.y)
        w = {"foot_" + side: 1.0}
        w = mix_weights(w, {"ball_" + side: 1.0}, k)
        kk = smoothstep(0.105, 0.150, p.z) * smoothstep(-0.02, 0.02, p.y - ank.y + 0.03)
        return normalize_weights(mix_weights(w, {"calf_" + side: 1.0}, kk * 0.6))

    rings = []
    stations = BOOT_FOOT if lodi(cfg) < 2 else [BOOT_FOOT[i] for i in (0, 1, 3, 5, 6, 8, 9)]
    for dy, hw, top, dx, bot in stations:
        y = ank.y + dy
        cx = ank.x + sign * dx
        zc = bot + (top - bot) * 0.36
        ring = []
        for j in range(n):
            a = 2 * math.pi * j / n
            ca, sa = math.cos(a), math.sin(a)
            if sa >= 0:
                x = math.copysign(abs(ca) ** 0.85, ca) * hw
                z = zc + abs(sa) ** 0.95 * (top - zc)
            else:
                x = math.copysign(abs(ca) ** 0.45, ca) * hw
                z = zc - abs(sa) ** 0.40 * (zc - bot)
            p = Vector((cx + x, y, z))
            ring.append(M.v(p, fw(p), region="boot", side=side))
        rings.append(ring)
    # growth goes toward -Y; (x, z) parameterisation is counter-clockwise seen from the front
    loft(M, rings, rect.sub(0, 0.0, 1, 0.55), SUIT, "boot")
    c0 = M.v(centroid(M, rings[0]), fw(centroid(M, rings[0])), region="boot")
    fan_cap(M, rings[0], c0, rect.sub(0.0, 0.56, 0.2, 0.66), SUIT, "boot", flip=True)
    c1 = centroid(M, rings[-1]) + Vector((0, -0.006, 0))
    c1v = M.v(c1, fw(c1), region="boot")
    fan_cap(M, rings[-1], c1v, rect.sub(0.22, 0.56, 0.42, 0.66), SUIT, "boot")
    # sole plate
    sole = []
    for dy, hw, top, dx, bot in stations:
        sole.append((ank.y + dy, ank.x + sign * dx, hw * 1.04))
    for z0, z1, shrink in ((-0.0005, 0.016, 1.0),):
        loops = []
        for z, k in ((z0, 0.93), (z0 + 0.004, 1.0), (z1, 1.0), (z1 + 0.002, 0.96)):
            left = [Vector((cx + hw * k, y, z)) for y, cx, hw in sole]
            right = [Vector((cx - hw * k, y, z)) for y, cx, hw in sole][::-1]
            pts = left + right
            # counter-clockwise seen from above
            area = sum(pts[i].x * pts[(i + 1) % len(pts)].y - pts[(i + 1) % len(pts)].x * pts[i].y
                       for i in range(len(pts)))
            if area < 0:
                pts.reverse()
            loops.append([M.v(p, fw(p), region="sole") for p in pts])
        loft(M, loops, rect.sub(0, 0.755, 1, 0.815), SUIT, "sole", smooth=False)
        for loop, flip, r in ((loops[0], True, rect.sub(0.0, 0.82, 0.3, 1.0)),
                              (loops[-1], False, rect.sub(0.32, 0.82, 0.62, 1.0))):
            nn = len(loop)
            h = nn // 2
            for k in range(h - 1):
                a, b, c, d = loop[k], loop[k + 1], loop[nn - 2 - k], loop[nn - 1 - k]
                idx = [a, b, c, d]
                if flip:
                    idx.reverse()
                M.f(idx, [r.at(k / h, 0), r.at((k + 1) / h, 0), r.at((k + 1) / h, 1), r.at(k / h, 1)], SUIT, "sole",
                    smooth=False)
    # shaft
    zs = [0.335, 0.300, 0.255, 0.205, 0.165, 0.130, 0.105]
    if lodi(cfg) == 2:
        zs = [0.335, 0.235, 0.140, 0.105]
    shaft = []
    nn = n_of(cfg, 24, 14, 10)
    for i, z in enumerate(zs):
        ring = []
        for j in range(nn):
            a = 2 * math.pi * j / nn * sign
            zz = max(z, 0.135)
            off = 0.0075 if i else 0.0105
            p = leg_point(side, zz, a, off)
            if z < 0.135:
                p.z = z
            w = normalize_weights(mix_weights({"calf_" + side: 1.0}, {"foot_" + side: 1.0},
                                              smoothstep(0.155, 0.095, z)))
            ring.append(M.v(p, w, region="boot", side=side))
        shaft.append(ring)
    shaft = shaft[::-1]
    if side == "r":
        pass
    # ensure counter-clockwise around +Z
    r0 = shaft[0]
    area = sum(M.co[r0[i]].x * M.co[r0[(i + 1) % nn]].y - M.co[r0[(i + 1) % nn]].x * M.co[r0[i]].y
               for i in range(nn))
    if area < 0:
        shaft = [r[::-1] for r in shaft]
    loft(M, shaft, rect.sub(0.45, 0.56, 1.0, 0.66), SUIT, "boot")
    # collar roll at the top of the boot
    top = shaft[-1]
    c = centroid(M, top)
    roll = []
    for dz, out in ((-0.004, 0.0018), (0.004, 0.0042), (0.010, 0.0012), (0.006, -0.0060)):
        roll.append([M.v(M.co[i] + Vector((0, 0, dz)) + (M.co[i] - c).normalized() * out, M.w[i], region="boot")
                     for i in top])
    loft(M, roll, rect.sub(0.45, 0.68, 1.0, 0.75), SUIT, "boot", smooth=False)
    # team trim ring on the boot
    ringz = []
    for z, off in ((0.296, 0.0080), (0.301, 0.0112), (0.309, 0.0112), (0.314, 0.0080)):
        ringz.append([M.v(leg_point(side, z, 2 * math.pi * j / nn * sign, off), {"calf_" + side: 1.0},
                          region="trim") for j in range(nn)])
    area = sum(M.co[ringz[0][i]].x * M.co[ringz[0][(i + 1) % nn]].y -
               M.co[ringz[0][(i + 1) % nn]].x * M.co[ringz[0][i]].y for i in range(nn))
    if area < 0:
        ringz = [r[::-1] for r in ringz]
    loft(M, ringz, trim(0 if side == "l" else 1), ACCENT, "trim", smooth=False)


def build_leg_armor(M, cfg, side):
    calf = {"calf_" + side: 1.0}
    rows, cols = n_of(cfg, 8, 5, 3), n_of(cfg, 9, 7, 4)
    half = 1.22

    def shin(u, v):
        z = 0.170 + (0.418 - 0.170) * v
        k = 1.0 - 0.42 * smoothstep(0.72, 1.0, v) - 0.30 * smoothstep(0.30, 0.0, v)
        a = (u - 0.5) * 2 * half * k
        return z, a

    def shin_pt(u, v):
        z, a = shin(u, v)
        return leg_point(side, z, a, 0.0095)

    def shin_n(u, v):
        z, a = shin(u, v)
        return (leg_point(side, z, a, 0.03) - leg_point(side, z, a, 0.0)).normalized()

    if side == "l":
        fn, nf = shin_pt, shin_n
    else:
        def fn(u, v):
            return shin_pt(1 - u, v)

        def nf(u, v):
            return shin_n(1 - u, v)
    grid_plate(M, rows, cols, fn, nf, 0.0085, UV["shin_" + side], ARMOR, calf, region="plate")

    def knee(u, v):
        z = 0.462 + (0.578 - 0.462) * v
        k = math.sin(math.pi * (0.16 + 0.70 * v)) ** 0.6
        a = (u - 0.5) * 2 * 0.95 * k
        return z, a

    def knee_pt(u, v):
        uu = u if side == "l" else 1 - u
        z, a = knee(uu, v)
        bulge = 0.008 * math.sin(math.pi * uu) * math.sin(math.pi * v)
        return leg_point(side, z, a, 0.0065 + bulge)

    def knee_n(u, v):
        uu = u if side == "l" else 1 - u
        z, a = knee(uu, v)
        return (leg_point(side, z, a, 0.03) - leg_point(side, z, a, 0.0)).normalized()

    grid_plate(M, n_of(cfg, 7, 5, 3), n_of(cfg, 8, 6, 4), knee_pt, knee_n, 0.0085, UV["knee_" + side], ARMOR,
               {"knee_half_" + side: 0.88, "calf_" + side: 0.12}, region="plate")
    # accent chevron on the shin plate
    def ch(u, v):
        uu = u if side == "l" else 1 - u
        a = (uu - 0.5) * 2 * 0.60
        z = 0.345 - 0.030 * (1 - abs(uu - 0.5) * 2) + 0.012 * v
        return leg_point(side, z, a, 0.0095 + 0.0090)

    def chn(u, v):
        return Vector((0, -1, 0))

    grid_plate(M, 2, 7, ch, chn, 0.0016, trim(2 if side == "l" else 3), ACCENT, calf, round_edge=False,
               smooth=False, region="trim")


def build_thigh_rig(M, cfg):
    """Strap and compact holster on the right thigh."""
    w = {"thigh_r": 1.0}
    nn = n_of(cfg, 24, 16, 10)
    rings = []
    for z, off in ((0.688, 0.0012), (0.694, 0.0062), (0.722, 0.0062), (0.728, 0.0012)):
        rings.append([M.v(leg_point("r", z, -2 * math.pi * j / nn, off), w, region="strap") for j in range(nn)])
    area = sum(M.co[rings[0][i]].x * M.co[rings[0][(i + 1) % nn]].y - M.co[rings[0][(i + 1) % nn]].x *
               M.co[rings[0][i]].y for i in range(nn))
    if area < 0:
        rings = [r[::-1] for r in rings]
    loft(M, rings, UV["thigh"].sub(0, 0, 1, 0.4), ARMOR, "gear", smooth=False)
    c = leg_point("r", 0.695, math.radians(80), 0.022)
    n = (leg_point("r", 0.695, math.radians(80), 0.05) - leg_point("r", 0.695, math.radians(80), 0)).normalized()
    up = Vector((0, 0, 1))
    side = up.cross(n).normalized()
    rounded_box(M, c, (side, n, up), (0.052, 0.026, 0.092), UV["thigh"].sub(0, 0.45, 0.6, 1.0), ARMOR, "gear",
                bevel=0.45, w=w)
    rounded_box(M, c + n * 0.0145 + up * 0.014, (side, n, up), (0.026, 0.006, 0.010), trim(4), ACCENT, "trim",
                bevel=0.3, w=w)


def build_belt(M, cfg):
    w = {"pelvis": 0.55, "spine_01": 0.45}
    band(M, cfg, 1.022, 1.062, 0.0035, 0.0075, UV["belt"], w, nz=2)
    # buckle
    c = torso_point(1.042, 0.0, 0.0150)
    n = torso_normal(1.042, 0.0)
    up = Vector((0, 0, 1))
    sd = up.cross(n).normalized()
    rounded_box(M, c, (sd, n, up), (0.062, 0.012, 0.040), UV["dock"].sub(0, 0, 1, 0.5), ARMOR, "gear",
                bevel=0.4, w=w)
    rounded_box(M, c + n * 0.0075, (sd, n, up), (0.030, 0.004, 0.010), trim(5), ACCENT, "trim", bevel=0.3, w=w)
    # pouches on the right back hip
    for i, (phi, z, size) in enumerate(((-1.95, 1.000, (0.062, 0.034, 0.078)), (-2.55, 1.005, (0.056, 0.030, 0.064)))):
        c = torso_point(z, phi, 0.019)
        n = torso_normal(z, phi)
        n.z = 0
        n.normalize()
        sd = up.cross(n).normalized()
        wp = {"pelvis": 0.8, "spine_01": 0.2}
        rect = UV["pouch"] if i == 0 else UV["pouch2"]
        rounded_box(M, c, (sd, n, up), size, rect, ARMOR, "gear", bevel=0.55, w=wp)
        rounded_box(M, c + up * size[2] * 0.30 + n * size[1] * 0.42, (sd, n, up),
                    (size[0] * 0.92, size[1] * 0.35, size[2] * 0.36), rect.sub(0, 0, 0.5, 0.3), ARMOR, "gear",
                    bevel=0.5, w=wp)
    # beacon dock plate
    bp = beacon_frame()["pos"]
    rounded_box(M, bp + Vector((0, -0.022, 0.004)), ((1, 0, 0), (0, 1, 0), (0, 0, 1)), (0.070, 0.022, 0.086),
                UV["dock"].sub(0, 0.55, 1, 1.0), ARMOR, "gear", bevel=0.4, w={"pelvis": 1.0})


def build_torso_armor(M, cfg):
    sp3 = {"spine_03": 1.0}
    # asymmetric chest plate over the right side and sternum
    def cz(u, v):
        top = 1.452 - 0.030 * smoothstep(0.55, 1.0, u) - 0.012 * smoothstep(0.35, 0.0, u)
        bot = 1.362 + 0.022 * smoothstep(0.45, 1.0, u) + 0.0 * u
        return bot + (top - bot) * v

    def cphi(u, v):
        lo, hi = -1.05, 0.42 - 0.22 * (1 - v)
        return lo + (hi - lo) * u

    torso_patch(M, cfg, cz, cphi, n_of(cfg, 7, 5, 3), n_of(cfg, 13, 8, 5), 0.0075, 0.0095, UV["chest"], ARMOR,
                sp3, region="plate")
    # team icon badge on the left chest
    def iz(u, v):
        return 1.368 + 0.040 * v

    def iphi(u, v):
        return 0.55 + 0.28 * u

    torso_patch(M, cfg, iz, iphi, 4, 5, 0.0048, 0.0042, ICON_CHEST, ACCENT, sp3, round_edge=False, smooth=False,
                region="icon", soft=True)
    # back plate with the uplink node
    def bz(u, v):
        bot = 1.268 + 0.022 * abs(u - 0.5) * 2
        top = 1.430 - 0.012 * abs(u - 0.5) * 2
        return bot + (top - bot) * v

    def bphi(u, v):
        half = 0.50 + 0.30 * v
        return math.pi - half + 2 * half * u

    torso_patch(M, cfg, bz, bphi, n_of(cfg, 7, 5, 3), n_of(cfg, 11, 7, 5), 0.0070, 0.0115, UV["back"], ARMOR, sp3,
                region="plate")
    c = torso_point(1.355, math.pi, 0.0215)
    n = torso_normal(1.355, math.pi)
    cylinder(M, c, c + n * 0.010, 0.019, 0.015, n_of(cfg, 16, 10, 8), trim(6), ACCENT, "trim", w=sp3,
             smooth=False)
    # spine segments below the back plate
    if lodi(cfg) < 2:
        for i, z in enumerate((1.225, 1.180, 1.135)):
            c = torso_point(z, math.pi, 0.0085)
            n = torso_normal(z, math.pi)
            up = Vector((0, 0, 1))
            sd = up.cross(n).normalized()
            wz = [{"spine_02": 0.7, "spine_03": 0.3}, {"spine_02": 0.9, "spine_01": 0.1},
                  {"spine_01": 0.6, "spine_02": 0.4}][i]
            rounded_box(M, c, (sd, n, up), (0.052 - i * 0.006, 0.013, 0.030), UV["strap"].sub(0, i / 3, 1, (i + 1) / 3),
                        ARMOR, "gear", bevel=0.45, w=wz)
    # high collar
    wc = {"spine_03": 0.75, "neck_01": 0.25}
    band(M, cfg, 1.4820, 1.5130, 0.0040, 0.0065, UV["collar"].sub(0, 0, 1, 1), wc, nz=2)
    band(M, cfg, 1.4955, 1.4995, 0.0108, 0.0016, trim(7), wc, mat=ACCENT, nz=1, phi0=-1.2, phi1=1.2,
         seg=n_of(cfg, 16, 10, 8))


def build_pauldron(M, cfg):
    """Layered shoulder guard on the cybernetic (right) side."""
    S, E, W, lu, lf = arm_path("r")
    d = (E - S).normalized()
    up = Vector((0, 0, 1))
    top = (up - d * up.dot(d)).normalized()
    fwd = d.cross(top).normalized()
    # rigid on the upper-arm twist bone: it follows the arm's full swing but only part of its roll. A blend with the
    # half-swing shoulder bone pulled the plate into the arm when the arm went overhead.
    w = {"upperarm_twist_r": 1.0}

    def plate(s0, s1, r0, r1, span, rect, thick, rows, cols):
        def fn(u, v):
            s = s0 + (s1 - s0) * v
            k = 1.0 - 0.30 * v * v
            a = (u - 0.5) * 2 * span * k
            r = r0 + (r1 - r0) * v
            c = S + d * s
            return c + (top * math.cos(a) + fwd * math.sin(a)) * r

        def nf(u, v):
            return (fn(u, v) - (S + d * (s0 + (s1 - s0) * v))).normalized()

        return grid_plate(M, rows, cols, fn, nf, thick, rect, ARMOR, w, region="plate")

    plate(-0.040, 0.062, 0.050, 0.064, 1.75, UV["pauldron"], 0.0090, n_of(cfg, 7, 5, 3), n_of(cfg, 13, 8, 5))
    plate(0.045, 0.118, 0.0585, 0.0500, 1.45, UV["pauldron2"], 0.0070, n_of(cfg, 5, 4, 3), n_of(cfg, 11, 7, 5))
    # team icon on the pauldron (reads from the top-down camera)
    def fi(u, v):
        s = -0.016 + 0.056 * v
        a = (u - 0.5) * 0.95
        r = 0.050 + (0.064 - 0.050) * (s + 0.040) / 0.102 + 0.0105
        return S + d * s + (top * math.cos(a) + fwd * math.sin(a)) * r

    def fin(u, v):
        return (fi(u, v) - (S + d * (-0.016 + 0.056 * v))).normalized()

    grid_plate(M, 4, 5, fi, fin, 0.0022, ICON_SHOULDER, ACCENT, w, round_edge=False, smooth=False, region="icon")
    def tr(u, v):
        s = 0.064 + 0.006 * v
        a = (u - 0.5) * 2 * 1.15
        return S + d * s + (top * math.cos(a) + fwd * math.sin(a)) * 0.0660

    def trn(u, v):
        return (tr(u, v) - (S + d * 0.067)).normalized()

    grid_plate(M, 2, n_of(cfg, 12, 8, 6), tr, trn, 0.0022, trim(8), ACCENT, w, round_edge=False, region="trim")


# ---------------------------------------------------------------- cybernetic right forearm and hand
def forearm_shell(M, cfg, s0, s1, profile, rect, w_fn, seg, gap_angle=None, dorsal=None, ulnar=None, d=None,
                  elbow=None, L=None):
    rings = []
    for t, rx, ry in profile:
        s = s0 + (s1 - s0) * t
        c = elbow + d * (s * L)
        ring = []
        for j in range(seg):
            a = 2 * math.pi * j / seg
            u = math.cos(a)
            v = math.sin(a)
            p = c + dorsal * (u * rx) + ulnar * (v * ry)
            ring.append(M.v(p, w_fn(s), region="cyber", s=s))
        rings.append(ring)
    # counter-clockwise around d
    if dorsal.cross(ulnar).dot(d) < 0:
        rings = [r[::-1] for r in rings]
    loft(M, rings, rect.sub(0, 0.12, 1, 0.88), ARMOR, "cyber")
    c0 = M.v(elbow + d * (s0 * L), w_fn(s0), region="cyber")
    fan_cap(M, rings[0], c0, rect.sub(0.0, 0.0, 0.12, 0.11), ARMOR, "cyber", flip=True, smooth=False)
    c1 = M.v(elbow + d * (s1 * L), w_fn(s1), region="cyber")
    fan_cap(M, rings[-1], c1, rect.sub(0.2, 0.0, 0.32, 0.11), ARMOR, "cyber", smooth=False)
    return rings


def build_cyber_forearm(M, cfg):
    E, W, d, dorsal, ulnar = forearm_frame("r")
    L = (W - E).length
    seg = n_of(cfg, 20, 12, 8)
    low = lambda s: {"lowerarm_r": 1.0}
    tw = lambda s: {"lowerarm_twist_r": 1.0}

    def core_w(s):
        return normalize_weights(mix_weights({"lowerarm_r": 1.0}, {"lowerarm_twist_r": 1.0}, smoothstep(0.3, 0.6, s)))

    kw = dict(dorsal=dorsal, ulnar=ulnar, d=d, elbow=E, L=L)
    # sleeve cuff / elbow collar
    forearm_shell(M, cfg, -0.200, -0.095, [(0.0, 0.040, 0.040), (0.25, 0.0455, 0.0455), (0.8, 0.043, 0.043),
                                           (1.0, 0.036, 0.036)], UV["elbow"].sub(0, 0, 1, 0.5),
                  lambda s: {"upperarm_r": 0.7, "elbow_half_r": 0.3}, seg, **kw)
    # elbow joint drum (axis across the arm)
    cylinder(M, E - ulnar * 0.036, E + ulnar * 0.036, 0.030, 0.030, seg, UV["elbow"].sub(0, 0.5, 1, 1.0), ARMOR,
             "cyber", w={"elbow_half_r": 1.0}, bevel=0.006, up=d, smooth=False)
    for sgn in (-1, 1):
        cylinder(M, E + ulnar * (sgn * 0.0355), E + ulnar * (sgn * 0.0405), 0.015, 0.012, seg, trim(9), ACCENT,
                 "trim", w={"elbow_half_r": 1.0}, up=d, smooth=False)
    # inner core
    forearm_shell(M, cfg, 0.02, 0.99, [(0.0, 0.020, 0.020), (0.3, 0.022, 0.022), (0.6, 0.019, 0.019),
                                       (1.0, 0.017, 0.020)], UV["core"], core_w, max(8, seg - 6), **kw)
    # pistons
    if lodi(cfg) < 2:
        for sgn in (-1, 1):
            cylinder(M, E + d * (0.10 * L) - dorsal * 0.020 + ulnar * (sgn * 0.017),
                     E + d * (0.55 * L) - dorsal * 0.022 + ulnar * (sgn * 0.014), 0.0055, 0.0055, 8,
                     UV["core"].sub(0, 0, 0.3, 0.3), ARMOR, "cyber", w={"lowerarm_r": 1.0}, up=(0, 0, 1))
    # upper shell
    forearm_shell(M, cfg, 0.10, 0.46, [(0.0, 0.030, 0.030), (0.07, 0.038, 0.038), (0.35, 0.041, 0.040),
                                       (0.80, 0.0365, 0.035), (0.93, 0.034, 0.033), (1.0, 0.028, 0.027)],
                  UV["fore_up"], low, seg, **kw)
    # lower shell
    forearm_shell(M, cfg, 0.515, 0.945, [(0.0, 0.028, 0.028), (0.08, 0.0345, 0.0345), (0.45, 0.0335, 0.0345),
                                         (0.85, 0.0270, 0.0310), (1.0, 0.022, 0.028)], UV["fore_lo"], tw, seg, **kw)
    # wrist joint
    cylinder(M, E + d * (0.955 * L), E + d * (1.020 * L), 0.0215, 0.0215, seg, UV["wrist"], ARMOR, "cyber",
             w={"lowerarm_twist_r": 0.5, "hand_r": 0.5}, bevel=0.004, squash=1.25, up=dorsal, smooth=False)
    # accent light strips on the dorsal side of the upper shell and the ulnar side
    for sgn in (-1, 1):
        c = E + d * (0.28 * L) + dorsal * 0.0375 + ulnar * (sgn * 0.017)
        rounded_box(M, c, (ulnar, dorsal, d), (0.0050, 0.0055, 0.070), trim(10), ACCENT, "trim", bevel=0.3,
                    w={"lowerarm_r": 1.0})


def build_cyber_hand(M, cfg):
    f, s, n = hand_frame()
    s, n, f = mx(s, "r"), mx(n, "r"), mx(f, "r")
    hd = mx(J["hand"], "r")
    w = {"hand_r": 1.0}
    chains = finger_chain("r")

    def P(fa, sa, na):
        return hd + f * fa + s * sa + n * na

    # palm: lofted shell
    stations = [(0.006, 0.0245, 0.0125, 0.002), (0.026, 0.0345, 0.0140, 0.002), (0.052, 0.0400, 0.0125, 0.001),
                (0.074, 0.0420, 0.0110, 0.000), (0.084, 0.0405, 0.0085, 0.000)]
    if lodi(cfg) == 2:
        stations = [stations[0], stations[2], stations[4]]
    nn = n_of(cfg, 16, 12, 8)
    rings = []
    for fa, hw, th, sc in stations:
        ring = []
        for j in range(nn):
            a = 2 * math.pi * j / nn
            ca, sa = math.cos(a), math.sin(a)
            x = math.copysign(abs(ca) ** 0.55, ca) * hw + sc
            y = math.copysign(abs(sa) ** 0.55, sa) * th
            ring.append(M.v(P(fa, x, y), w, region="cyber_palm"))
        rings.append(ring)
    if s.cross(n).dot(f) < 0:
        rings = [r[::-1] for r in rings]
    loft(M, rings, UV["palm"].sub(0, 0.12, 1, 0.75), ARMOR, "cyber", smooth=False)
    for ring, fa, flip, r in ((rings[0], 0.004, True, UV["palm"].sub(0, 0, 0.2, 0.11)),
                              (rings[-1], 0.086, False, UV["palm"].sub(0.25, 0, 0.45, 0.11))):
        c = M.v(P(fa, 0.0, 0.0), w, region="cyber_palm")
        fan_cap(M, ring, c, r, ARMOR, "cyber", flip=flip, smooth=False)
    # dorsal plate and light
    rounded_box(M, P(0.047, 0.001, -0.0150), (s, f, -n), (0.055, 0.050, 0.008), UV["palm"].sub(0, 0.78, 0.55, 1.0),
                ARMOR, "cyber", bevel=0.6, w=w)
    rounded_box(M, P(0.047, 0.001, -0.0196), (s, f, -n), (0.024, 0.008, 0.003), trim(11), ACCENT, "trim",
                bevel=0.3, w=w)
    # fingers
    seg = n_of(cfg, 10, 6, 4)
    names = ["index", "middle", "ring", "pinky", "thumb"]
    for fi, name in enumerate(names):
        pts = chains[name]
        rad = 0.0090 if name != "thumb" else 0.0110
        if name == "pinky":
            rad = 0.0078
        cell = Rect(UV["fingers"].u0 + (UV["fingers"].u1 - UV["fingers"].u0) * fi / 5, UV["fingers"].v0,
                    UV["fingers"].u0 + (UV["fingers"].u1 - UV["fingers"].u0) * (fi + 1) / 5 - 0.004,
                    UV["fingers"].v1)
        if name == "thumb":
            # thumb root mount
            cylinder(M, P(0.020, 0.018, 0.004), pts[0], 0.0140, 0.0115, seg, UV["thumb"], ARMOR, "cyber", w=w,
                     up=(0, 0, 1))
        for k in range(3):
            a, b = pts[k], pts[k + 1]
            dd = (b - a).normalized()
            bone = {"%s_0%d_r" % (name, k + 1): 1.0}
            L = (b - a).length
            r0 = rad * (1.0 - 0.10 * k)
            gap = 0.0026 if k else 0.0012
            x, y, z = frame_from(dd, -n)
            levels = [(gap, r0 * 0.70), (gap + 0.0028, r0), (L * 0.62, r0 * 0.90), (L - 0.0016, r0 * 0.66)]
            if lodi(cfg) == 2:
                levels = [(gap, r0), (L, r0 * 0.8)]
            rr = []
            for h, r in levels:
                rr.append(ring_at(M, a + dd * h, x, y, superellipse(seg, r, r, 2.6), bone, region="cyber_finger"))
            loft(M, rr, cell.sub(0, k / 3, 0.8, (k + 1) / 3 - 0.02), ARMOR, "cyber", smooth=False)
            c0 = M.v(a + dd * gap * 0.8, bone, region="cyber_finger")
            fan_cap(M, rr[0], c0, cell.sub(0.82, k / 3, 0.9, k / 3 + 0.1), ARMOR, "cyber", flip=True, smooth=False)
            if k < 2:
                c1 = M.v(a + dd * (L - 0.0004), bone, region="cyber_finger")
                fan_cap(M, rr[-1], c1, cell.sub(0.91, k / 3, 0.99, k / 3 + 0.1), ARMOR, "cyber", smooth=False)
            else:
                dome_cap(M, rr[-1], dd, rad * 0.55, cell.sub(0.82, 0.75, 0.99, 0.95), ARMOR, "cyber",
                         steps=1 if lodi(cfg) < 2 else 0, w=bone, region="cyber_tip")
            # joint pin
            if lodi(cfg) < 2 and k > 0:
                side = dd.cross(n).normalized()
                cylinder(M, a - side * r0 * 0.92, a + side * r0 * 0.92, r0 * 0.48, r0 * 0.48, 8,
                         cell.sub(0.82, 0.3 + 0.1 * k, 0.99, 0.38 + 0.1 * k), ARMOR, "cyber", w=bone, up=dd,
                         smooth=False)


def build_emitter(M, cfg):
    ef = emitter_frame()
    E, W, d, dorsal, ulnar = forearm_frame("r")
    L = ef["length"]
    w = {"lowerarm_twist_r": 1.0}
    seg = n_of(cfg, 16, 10, 8)
    base = ef["base"]
    rounded_box(M, base, (ulnar, dorsal, d), (0.046, 0.022, 0.118), UV["emitter"], ARMOR, "emitter", bevel=0.6, w=w,
                region="emitter")
    # barrel over the back of the hand
    b0 = base + d * 0.050 + dorsal * 0.006
    m = ef["muzzle"]
    cylinder(M, b0, m, 0.0118, 0.0108, seg, UV["barrel"].sub(0, 0, 1, 0.75), ARMOR, "emitter", w=w, up=dorsal,
             bevel=0.0015, smooth=False)
    cylinder(M, m - d * 0.010, m + d * 0.002, 0.0135, 0.0135, seg, trim(12), ACCENT, "trim", w=w, up=dorsal,
             cap=False, smooth=False)
    cylinder(M, m - d * 0.002, m + d * 0.0005, 0.0075, 0.0075, seg, UV["barrel"].sub(0, 0.78, 0.4, 1.0), ARMOR,
             "emitter", w=w, up=dorsal, smooth=False)
    # cell cradle rails
    cell = ef["cell"]
    for sgn in (-1, 1):
        rounded_box(M, cell - dorsal * 0.0135 + ulnar * (sgn * 0.0135), (ulnar, dorsal, d), (0.0055, 0.0130, 0.050),
                    UV["hinge"].sub(0, 0, 0.5, 0.5), ARMOR, "emitter", bevel=0.4, w=w)
    rounded_box(M, cell - dorsal * 0.0145 - d * 0.0285, (ulnar, dorsal, d), (0.030, 0.012, 0.006),
                UV["hinge"].sub(0.5, 0, 1, 0.5), ARMOR, "emitter", bevel=0.4, w=w)


def build_cell(M, cfg):
    ef = emitter_frame()
    E, W, d, dorsal, ulnar = forearm_frame("r")
    c = ef["cell"]
    w = {"cell_r": 1.0}
    seg = n_of(cfg, 16, 10, 8)
    cylinder(M, c - d * 0.0245, c + d * 0.0245, 0.0112, 0.0112, seg, UV["cell"], ARMOR, "cell", w=w,
             bevel=0.0028, up=dorsal, smooth=False, region="cell")
    cylinder(M, c - d * 0.008, c + d * 0.008, 0.0119, 0.0119, seg, trim(13), ACCENT, "trim", w=w, up=dorsal,
             cap=False, smooth=False)
    cylinder(M, c + d * 0.0245, c + d * 0.0285, 0.0055, 0.0050, max(8, seg - 4), UV["cell"].sub(0, 0, 0.3, 0.3),
             ARMOR, "cell", w=w, up=dorsal, smooth=False)


def build_blade(M, cfg):
    bf = blade_frame()
    E, W, d, dorsal, ulnar = forearm_frame("r")
    hinge = bf["hinge"]
    length = bf["length"]
    w = {"blade_r": 1.0}
    seg = n_of(cfg, 9, 6, 4)
    # retracted: blade lies along the forearm pointing back toward the elbow
    rings = []
    for i in range(seg + 1):
        t = i / seg
        x = 0.010 + (length - 0.010) * t
        width = 0.0170 * (1 - 0.15 * t) if t < 0.72 else 0.0170 * 0.892 * max(0.04, (1 - t) / 0.28) ** 0.85
        thick = 0.0036 * (1 - 0.5 * t)
        curve = 0.010 * t * t
        c = hinge - d * x + ulnar * (0.002 + curve * 0.3) + dorsal * (curve)
        pts = [c + dorsal * width, c + ulnar * thick, c - dorsal * width * 0.82, c - ulnar * thick]
        rings.append([M.v(p, w, region="blade", t=t) for p in pts])
    # orient counter-clockwise around -d
    if dorsal.cross(ulnar).dot(-d) < 0:
        rings = [r[::-1] for r in rings]
    loft(M, rings, UV["blade"].sub(0, 0.05, 0.92, 0.95), ARMOR, "blade", smooth=False)
    for ring, flip, rr in ((rings[0], True, UV["blade"].sub(0.93, 0.05, 0.99, 0.45)),
                           (rings[-1], False, UV["blade"].sub(0.93, 0.55, 0.99, 0.95))):
        M.f(ring[::-1] if flip else ring, [rr.at(0, 0), rr.at(1, 0), rr.at(1, 1), rr.at(0, 1)], ARMOR, "blade",
            smooth=False)
    # luminous edge
    strip = []
    for i in range(seg):
        t = i / seg * 0.93 + 0.04
        x = 0.010 + (length - 0.010) * t
        width = 0.0170 * (1 - 0.15 * t) if t < 0.72 else 0.0170 * 0.892 * max(0.04, (1 - t) / 0.28) ** 0.85
        curve = 0.010 * t * t
        c = hinge - d * x + ulnar * (0.002 + curve * 0.3) + dorsal * (curve - width * 0.80)
        pts = [c + dorsal * 0.0022, c + ulnar * 0.0024, c - dorsal * 0.0030, c - ulnar * 0.0024]
        strip.append([M.v(p, w, region="trim") for p in pts])
    if dorsal.cross(ulnar).dot(-d) < 0:
        strip = [r[::-1] for r in strip]
    loft(M, strip, trim(14), ACCENT, "trim", smooth=False)
    for ring, flip in ((strip[0], True), (strip[-1], False)):
        M.f(ring[::-1] if flip else ring, [trim(14).at(0, 0), trim(14).at(0.1, 0), trim(14).at(0.1, 0.1),
                                           trim(14).at(0, 0.1)], ACCENT, "trim", smooth=False)
    # hinge boss
    cylinder(M, hinge - dorsal * 0.020, hinge + dorsal * 0.020, 0.0105, 0.0105, n_of(cfg, 12, 8, 6), UV["hinge"].sub(0, 0.5, 1, 1.0),
             ARMOR, "cyber", w={"lowerarm_twist_r": 1.0}, bevel=0.002, up=d, smooth=False)
    cylinder(M, hinge - ulnar * 0.004 - d * 0.0, hinge - ulnar * 0.024, 0.009, 0.010, 8, UV["hinge"].sub(0, 0.5, 0.3, 0.7),
             ARMOR, "cyber", w={"lowerarm_twist_r": 1.0}, up=d, smooth=False)


def build_beacon(M, cfg, offset=None, bone="beacon", unfolded=False, mesh_only=False):
    p = Vector(offset) if offset is not None else beacon_frame()["pos"]
    w = {bone: 1.0}
    seg = n_of(cfg, 20, 12, 8)
    if unfolded:
        axis = Vector((0, 0, 1))
        up = Vector((0, -1, 0))
    else:
        axis = Vector((0, 1, 0))
        up = Vector((0, 0, 1))
    cylinder(M, p - axis * 0.010, p + axis * 0.014, 0.040, 0.037, seg, UV["beacon"].sub(0, 0, 1, 0.55), ARMOR,
             "beacon", w=w, bevel=0.0045, up=up, smooth=False, region="beacon")
    cylinder(M, p + axis * 0.0135, p + axis * 0.017, 0.030, 0.027, seg, trim(15), ACCENT, "trim", w=w, up=up,
             cap=False, smooth=False)
    ellipsoid(M, p + axis * 0.0150, (frame_from(axis, up)[0], frame_from(axis, up)[1], axis), (0.018, 0.018, 0.0095),
              max(8, seg - 6), 6 if seg > 8 else 4, trim(15), ACCENT, "trim", w=w)
    x, y, a = frame_from(axis, up)
    for k in range(3):
        ang = 2 * math.pi * k / 3 + math.pi / 2
        rd = x * math.cos(ang) + y * math.sin(ang)
        if unfolded:
            p0 = p + rd * 0.030 - axis * 0.006
            p1 = p + rd * 0.078 - axis * 0.038
            cylinder(M, p0, p1, 0.0055, 0.0040, 8, UV["beacon"].sub(0.0, 0.6, 0.5, 0.8), ARMOR, "beacon", w=w, up=rd)
            cylinder(M, p1 + axis * 0.002, p1 - axis * 0.005, 0.0085, 0.0085, 8, UV["beacon"].sub(0.5, 0.6, 1.0, 0.8),
                     ARMOR, "beacon", w=w, up=rd)
        else:
            c = p + rd * 0.0405 + axis * 0.002
            rounded_box(M, c, (rd.cross(axis).normalized(), rd, axis), (0.012, 0.0085, 0.030),
                        UV["beacon"].sub(0.0, 0.6, 1.0, 1.0), ARMOR, "beacon", bevel=0.45, w=w)


def build_wristband(M, cfg):
    S, E, W, lu, lf = arm_path("l")
    d = (W - E).normalized()
    f, sdir, n = hand_frame()
    seg = n_of(cfg, 24, 16, 10)
    x = (sdir - d * sdir.dot(d)).normalized()
    y = d.cross(x).normalized()
    w = {"lowerarm_twist_l": 1.0}
    rings = []
    total = lu + lf
    for off, grow in ((-0.062, 0.0006), (-0.056, 0.0050), (-0.020, 0.0048), (-0.014, 0.0005)):
        s = total + off
        p, _ = arm_point("l", s)
        rx = catmull(ARM, s, 1) + grow
        ry = catmull(ARM, s, 2) + grow
        rings.append(ring_at(M, p, x, y, superellipse(seg, rx, ry), w, region="band"))
    loft(M, rings, UV["band"], ARMOR, "gear", smooth=False)
    rings = []
    for off, grow in ((-0.043, 0.0046), (-0.041, 0.0066), (-0.034, 0.0066), (-0.032, 0.0046)):
        s = total + off
        p, _ = arm_point("l", s)
        rings.append(ring_at(M, p, x, y, superellipse(seg, catmull(ARM, s, 1) + grow, catmull(ARM, s, 2) + grow),
                             w, region="trim"))
    loft(M, rings, trim(1), ACCENT, "trim", smooth=False)


def build_gear(M, cfg):
    for side in ("l", "r"):
        build_boot(M, cfg, side)
        build_leg_armor(M, cfg, side)
    build_thigh_rig(M, cfg)
    build_belt(M, cfg)
    build_torso_armor(M, cfg)
    build_pauldron(M, cfg)
    build_wristband(M, cfg)
    build_cyber_forearm(M, cfg)
    build_cyber_hand(M, cfg)
    build_emitter(M, cfg)
    build_cell(M, cfg)
    build_blade(M, cfg)
    build_beacon(M, cfg)
