"""Hair: scalp shell with undercut, swept fringe locks, short ponytail and its tie.

All geometry is fitted to the generated head by ray casting from the skull centre."""
import math
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from mg_params import J, MAT
from mg_meshlib import Mesh, Rect, loft, fan_cap, ring_at, mix_weights, normalize_weights, smoothstep, frame_from

HAIR, ACCENT = MAT["M_Hair"], MAT["M_Accent"]
C = Vector((0.0, 0.014, 1.682))

UV_CAP = Rect(0.005, 0.505, 0.995, 0.995)
UV_LOCKS = [Rect(0.005 + i * 0.125, 0.060, 0.125 + i * 0.125 - 0.005, 0.495) for i in range(8)]


class Scalp:
    def __init__(self, M):
        verts = [tuple(p) for p in M.co]
        polys = [f for f, part in zip(M.faces, M.part) if part == "head"]
        self.bvh = BVHTree.FromPolygons(verts, polys, epsilon=0.0)

    def dir(self, az, el):
        a, e = math.radians(az), math.radians(el)
        return Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))

    def hit(self, az, el):
        d = self.dir(az, el)
        loc, nrm, idx, dist = self.bvh.ray_cast(C + d * 0.4, -d, 0.5)
        if loc is None:
            loc = C + d * 0.09
        return loc, d

    def point(self, az, el, h):
        p, d = self.hit(az, el)
        return p + d * h, d

    def el_for_z(self, az, z):
        lo, hi = -40.0, 89.0
        for _ in range(24):
            mid = (lo + hi) / 2
            if self.hit(az, mid)[0].z < z:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2


HAIRLINE = [(0, 1.7385), (18, 1.7420), (36, 1.7300), (52, 1.7150), (66, 1.6920), (76, 1.6750),
            (86, 1.7000), (100, 1.7050), (112, 1.6850), (125, 1.6400), (145, 1.6050), (165, 1.5900),
            (180, 1.5860)]


def hairline_z(az):
    a = abs(((az + 180) % 360) - 180)
    for (a0, z0), (a1, z1) in zip(HAIRLINE, HAIRLINE[1:]):
        if a0 <= a <= a1:
            t = (a - a0) / (a1 - a0)
            z = z0 + (z1 - z0) * t
            break
    else:
        z = HAIRLINE[-1][1]
    # the longer right side reaches a little lower than the shaved left side
    if ((az + 180) % 360) - 180 < 0:
        z -= 0.006 * smoothstep(40, 80, a) * (1 - smoothstep(110, 140, a))
    return z


def undercut(az, z):
    """1 where the hair is shaved short (left side and lower back)."""
    a = ((az + 180) % 360) - 180
    left = smoothstep(46, 62, a) * smoothstep(1.7455, 1.7385, z)
    nape = smoothstep(120, 150, abs(a)) * smoothstep(1.668, 1.648, z)
    return max(left, nape)


def thickness(az, el, z):
    a = ((az + 180) % 360) - 180
    h = 0.0085
    h += 0.0085 * math.exp(-((a + 40) / 80.0) ** 2) * math.exp(-((el - 62) / 30.0) ** 2)   # swept volume
    h += 0.0030 * math.exp(-((el - 75) / 25.0) ** 2)
    uc = undercut(az, z)
    return h * (1 - uc) + 0.0022 * uc


def build_cap(M, cfg, scalp):
    cols = max(14, int(round(56 * cfg["hair_scale"])))
    rows = max(5, int(round(14 * cfg["hair_scale"])))
    az_list = [-180 + 360 * j / cols for j in range(cols + 1)]
    grid = []
    for k in range(rows + 1):
        row = []
        for j, az in enumerate(az_list):
            if j == cols:
                row.append(row[0])
                continue
            el0 = scalp.el_for_z(az, hairline_z(az))
            t = k / rows
            el = el0 + (86.0 - el0) * t
            p, d = scalp.hit(az, el)
            edge = smoothstep(0.0, 0.14, t)
            h = 0.0004 + (thickness(az, el, p.z) - 0.0004) * edge
            q = p + d * h
            row.append(M.v(q, {"head": 1.0}, region="haircap", uc=undercut(az, p.z), hl=t))
        grid.append(row)
    for k in range(rows):
        for j in range(cols):
            u0, u1 = j / cols, (j + 1) / cols
            v0, v1 = k / rows, (k + 1) / rows
            M.f([grid[k][j], grid[k][j + 1], grid[k + 1][j + 1], grid[k + 1][j]],
                [UV_CAP.at(u0, v0 * 0.93), UV_CAP.at(u1, v0 * 0.93), UV_CAP.at(u1, v1 * 0.93),
                 UV_CAP.at(u0, v1 * 0.93)], HAIR, "haircap")
    pole, d = scalp.point(0, 90, thickness(0, 90, 1.79))
    pv = M.v(pole, {"head": 1.0}, region="haircap", uc=0.0, hl=1.0)
    for j in range(cols):
        M.f([grid[rows][j], grid[rows][j + 1], pv],
            [UV_CAP.at(j / cols, 0.93), UV_CAP.at((j + 1) / cols, 0.93), UV_CAP.at((j + 0.5) / cols, 1.0)],
            HAIR, "haircap")


def catmull_path(pts, n):
    out = []
    m = len(pts)
    for i in range(n):
        t = i / (n - 1) * (m - 1)
        k = min(int(t), m - 2)
        u = t - k
        p0, p1, p2, p3 = pts[max(k - 1, 0)], pts[k], pts[k + 1], pts[min(k + 2, m - 1)]
        q = 0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u +
                   (-p0 + 3 * p1 - 3 * p2 + p3) * u * u * u)
        out.append(q)
    return out


def lock(M, path, width, thick, rect, seg_around, weights, normal_of, mat=HAIR, part="lock", root_taper=0.6,
         twist=0.0):
    """A tapered, flattened strand bundle along path."""
    n = len(path)
    rings = []
    for i in range(n):
        t = i / (n - 1)
        tan = (path[min(i + 1, n - 1)] - path[max(i - 1, 0)]).normalized()
        nrm = normal_of(path[i])
        nrm = (nrm - tan * nrm.dot(tan)).normalized()
        side = tan.cross(nrm).normalized()
        prof = math.sin(math.pi * min(1.0, 0.10 + 0.90 * t) ** 0.85) ** 0.75 if t < 0.999 else 0.0
        prof = max(prof, root_taper * (1 - t * 2.2)) if t < 0.45 else prof
        w = max(0.0009, width * prof * 0.5)
        h = max(0.0006, thick * prof * 0.5)
        a0 = twist * t
        ring = []
        for j in range(seg_around):
            a = 2 * math.pi * j / seg_around + a0
            ca, sa = math.cos(a), math.sin(a)
            ring.append(M.v(path[i] + side * (ca * w) + nrm * (sa * h), weights(t), region="lock", t=t))
        rings.append(ring)
    # rings are CCW around the tangent when (side, nrm, tan) is right handed
    flip = side.cross(nrm).dot(tan) < 0
    loft(M, rings, rect.sub(0, 0.04, 1, 0.96), mat, part, flip=flip)
    for end, idx, fl in (("start", 0, not flip), ("end", -1, flip)):
        c = M.v(path[idx], weights(0.0 if idx == 0 else 1.0), region="lock", t=0.0 if idx == 0 else 1.0)
        fan_cap(M, rings[idx], c, rect.sub(0.3, 0.0 if idx == 0 else 0.96, 0.7, 0.04 if idx == 0 else 1.0),
                mat, part, flip=fl)


# (az deg, el deg, lift m)
FRINGE = [
    ([(46, 60, 0.008), (16, 61, 0.023), (-18, 56, 0.027), (-48, 45, 0.022), (-70, 30, 0.013), (-78, 17, 0.010)],
     0.030, 0.011),
    ([(40, 70, 0.008), (8, 73, 0.022), (-34, 68, 0.027), (-70, 55, 0.022), (-94, 38, 0.015), (-106, 24, 0.010)],
     0.034, 0.012),
    ([(44, 52, 0.007), (20, 50, 0.021), (-6, 45, 0.023), (-28, 36, 0.019), (-42, 27, 0.012), (-47, 20, 0.009)],
     0.024, 0.009),
    ([(52, 55, 0.006), (34, 50, 0.016), (14, 44, 0.019), (-4, 39, 0.015), (-16, 33, 0.009)],
     0.018, 0.007),
    ([(30, 80, 0.008), (-30, 82, 0.022), (-80, 70, 0.022), (-108, 52, 0.016), (-122, 32, 0.010)],
     0.034, 0.011),
    ([(-55, 52, 0.010), (-80, 40, 0.018), (-92, 27, 0.015), (-100, 14, 0.011), (-112, 6, 0.010)],
     0.026, 0.009),
    ([(48, 66, 0.006), (58, 72, 0.012), (100, 74, 0.012), (140, 66, 0.011), (170, 55, 0.010)],
     0.028, 0.009),
    ([(12, 72, 0.010), (0, 92, 0.020), (180, 74, 0.018), (180, 55, 0.012)], 0.034, 0.010),
    ([(-18, 70, 0.012), (-90, 82, 0.020), (-165, 70, 0.018), (178, 50, 0.011)], 0.032, 0.010),
    ([(-45, 62, 0.012), (-95, 66, 0.018), (-140, 60, 0.015), (-172, 46, 0.010)], 0.030, 0.009),
    ([(38, 64, 0.008), (60, 84, 0.015), (150, 76, 0.014), (172, 62, 0.010)], 0.028, 0.009),
    ([(-78, 46, 0.010), (-115, 46, 0.015), (-145, 42, 0.012), (-166, 36, 0.009)], 0.026, 0.008),
]


def build_locks(M, cfg, scalp):
    hs = cfg["hair_scale"]
    seg_len = max(5, int(round(13 * hs)))
    seg_around = 8 if hs >= 1 else (6 if hs >= 0.6 else 4)
    use = FRINGE if hs >= 0.6 else [FRINGE[i] for i in (0, 1, 2, 4, 7, 9)]

    def normal_of(p):
        return (p - C).normalized()

    for i, (ctrl, width, thick) in enumerate(use):
        pts = [scalp.point(az, el, h)[0] for az, el, h in ctrl]
        path = catmull_path(pts, seg_len)
        wmul = 1.0 if hs >= 0.6 else 1.45
        lock(M, path, width * wmul, thick * wmul, UV_LOCKS[i % 8], seg_around, lambda t: {"head": 1.0},
             normal_of, twist=0.25 if i % 3 == 0 else -0.15)


def pony_weights(t):
    w = {"head": 1.0}
    w = mix_weights(w, {"pony_01": 1.0}, smoothstep(0.02, 0.20, t))
    w = mix_weights(w, {"pony_02": 1.0}, smoothstep(0.30, 0.52, t))
    w = mix_weights(w, {"pony_03": 1.0}, smoothstep(0.62, 0.84, t))
    return normalize_weights(w)


def build_ponytail(M, cfg, scalp):
    hs = cfg["hair_scale"]
    base = J["pony_01"]
    chain = [base + Vector((0, -0.006, -0.002)), J["pony_01"].lerp(J["pony_02"], 0.6) + Vector((0, 0, 0.010)),
             J["pony_02"] + Vector((0, 0.004, 0.000)), J["pony_03"] + Vector((0, 0.004, 0)), J["pony_end"]]
    seg_len = max(6, int(round(16 * hs)))
    seg_around = 8 if hs >= 1 else (6 if hs >= 0.6 else 4)
    offsets = [(0.000, 0.004, 0.000, 0.040, 0.026), (0.016, -0.001, 0.006, 0.026, 0.016),
               (-0.016, -0.001, 0.004, 0.026, 0.016), (0.008, 0.008, -0.010, 0.022, 0.014),
               (-0.009, 0.009, -0.018, 0.022, 0.014), (0.000, -0.008, -0.006, 0.024, 0.014)]
    if hs < 0.6:
        offsets = offsets[:3]

    def normal_of(p):
        return Vector((0, 1, 0.35)).normalized()

    for i, (ox, oy, oz, width, thick) in enumerate(offsets):
        pts = []
        for k, p in enumerate(chain):
            f = (0.25, 0.9, 1.15, 1.0, 0.55)[k]
            pts.append(p + Vector((ox * f, oy * f, oz * (k / 4.0))))
        path = catmull_path(pts, seg_len)
        lock(M, path, width, thick, UV_LOCKS[(i + 3) % 8], seg_around, pony_weights, normal_of,
             part="pony", root_taper=0.75, twist=0.5 if i % 2 else -0.4)
    # tie: a ring around the root of the tail (team coloured)
    axis = (chain[1] - chain[0]).normalized()
    center = chain[0].lerp(chain[1], 0.42)
    x, y, a = frame_from(axis, (1, 0, 0))
    major = 0.0205
    minor = 0.0050
    nu = max(8, int(round(20 * hs)))
    nv = 6 if hs >= 0.6 else 4
    rings = []
    for i in range(nu + 1):
        t = 2 * math.pi * (i % nu) / nu
        if i == nu:
            rings.append(rings[0])
            continue
        rd = x * math.cos(t) + y * math.sin(t) * 0.82
        ring = []
        for j in range(nv):
            p = 2 * math.pi * j / nv
            ring.append(M.v(center + rd * (major + minor * math.cos(p)) + a * (minor * math.sin(p)),
                            pony_weights(0.16), region="tie"))
        rings.append(ring)
    for i in range(nu):
        for j in range(nv):
            j1 = (j + 1) % nv
            uv = [(0.02 + 0.96 * i / nu, 0.02 + 0.10 * j / nv), (0.02 + 0.96 * (i + 1) / nu, 0.02 + 0.10 * j / nv),
                  (0.02 + 0.96 * (i + 1) / nu, 0.02 + 0.10 * (j + 1) / nv),
                  (0.02 + 0.96 * i / nu, 0.02 + 0.10 * (j + 1) / nv)]
            M.f([rings[i][j], rings[i + 1][j], rings[i + 1][j1], rings[i][j1]], uv, ACCENT, "tie")


def build_hair(M, cfg):
    scalp = Scalp(M)
    build_cap(M, cfg, scalp)
    build_locks(M, cfg, scalp)
    build_ponytail(M, cfg, scalp)
