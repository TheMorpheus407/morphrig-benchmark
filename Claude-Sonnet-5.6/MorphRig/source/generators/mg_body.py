"""Torso, legs, arms and the organic (left) hand with analytic skin weights and UVs."""
import math
from mathutils import Vector

from mg_params import J, V, MAT, hand_frame, FINGERS, THUMB_RADIUS
from mg_skeleton import finger_chain, mx
from mg_meshlib import (Mesh, Rect, loft, fan_cap, dome_cap, centroid, frame_from, mix_weights,
                        normalize_weights, smoothstep)

SKIN, SUIT = MAT["M_Skin"], MAT["M_Suit"]

# ---------------------------------------------------------------- UV atlas layout
UV_SUIT = dict(torso=Rect(0.005, 0.505, 0.995, 0.995), leg_l=Rect(0.005, 0.005, 0.245, 0.495),
               leg_r=Rect(0.255, 0.005, 0.495, 0.495), arm_r=Rect(0.505, 0.20, 0.745, 0.495),
               boot_l=Rect(0.755, 0.255, 0.995, 0.495), boot_r=Rect(0.755, 0.005, 0.995, 0.245),
               sleeve_extra=Rect(0.505, 0.005, 0.745, 0.19))
UV_SKIN = dict(head=Rect(0.005, 0.385, 0.995, 0.995), arm_l=Rect(0.005, 0.005, 0.355, 0.375),
               palm=Rect(0.365, 0.155, 0.585, 0.375), thumb=Rect(0.365, 0.005, 0.455, 0.145),
               fingers=Rect(0.595, 0.005, 0.795, 0.375), ear_l=Rect(0.805, 0.195, 0.995, 0.375),
               ear_r=Rect(0.805, 0.005, 0.995, 0.185))

# ---------------------------------------------------------------- torso profile
TORSO = [
    # z,     half-w, front,  back,  cy,    exp
    (0.905, 0.146, 0.072, 0.092, 0.004, 2.3),
    (0.935, 0.159, 0.085, 0.108, 0.004, 2.45),
    (0.975, 0.160, 0.090, 0.112, 0.004, 2.45),
    (1.030, 0.140, 0.086, 0.094, 0.006, 2.3),
    (1.090, 0.119, 0.080, 0.080, 0.008, 2.2),
    (1.140, 0.116, 0.079, 0.077, 0.010, 2.2),
    (1.200, 0.124, 0.084, 0.085, 0.012, 2.2),
    (1.262, 0.137, 0.090, 0.094, 0.014, 2.3),
    (1.325, 0.147, 0.092, 0.099, 0.016, 2.45),
    (1.390, 0.158, 0.088, 0.098, 0.018, 2.6),
    (1.438, 0.162, 0.070, 0.086, 0.020, 2.6),
    (1.462, 0.140, 0.058, 0.074, 0.022, 2.4),
    (1.484, 0.092, 0.050, 0.063, 0.022, 2.2),
    (1.506, 0.060, 0.047, 0.056, 0.022, 2.0),
]
NECK_TOP_Z = 1.506
PATCH_Z = (1.308, 1.458)


def catmull(table, z, col):
    n = len(table)
    if z <= table[0][0]:
        return table[0][col]
    if z >= table[-1][0]:
        return table[-1][col]
    i = 0
    while table[i + 1][0] < z:
        i += 1
    p1, p2 = table[i], table[i + 1]
    p0 = table[max(i - 1, 0)]
    p3 = table[min(i + 2, n - 1)]
    h = p2[0] - p1[0]
    t = (z - p1[0]) / h
    m1 = (p2[col] - p0[col]) / (p2[0] - p0[0]) * h
    m2 = (p3[col] - p1[col]) / (p3[0] - p1[0]) * h
    t2, t3 = t * t, t * t * t
    return ((2 * t3 - 3 * t2 + 1) * p1[col] + (t3 - 2 * t2 + t) * m1 +
            (-2 * t3 + 3 * t2) * p2[col] + (t3 - t2) * m2)


def gauss(x, s):
    return math.exp(-(x / s) ** 2)


def torso_bumps(x, z, front):
    """Radial displacement (metres) for anatomy. front: cos(phi) (1 front, -1 back)."""
    d = 0.0
    if front > 0:
        f = min(1.0, front * 1.6)
        for sx in (-0.064, 0.064):
            sz = 0.032 if z < 1.302 else 0.058
            d += 0.027 * gauss(x - sx, 0.042) * gauss(z - 1.302, sz) * f
        d -= 0.0035 * gauss(x, 0.012) * smoothstep(1.06, 1.12, z) * (1 - smoothstep(1.22, 1.27, z)) * f
        d -= 0.004 * gauss(x, 0.014) * gauss(z - 1.33, 0.04) * f
        d += 0.004 * gauss(z - 1.452 + 0.02 * abs(x) / 0.12, 0.008) * smoothstep(0.015, 0.04, abs(x)) * \
            (1 - smoothstep(0.10, 0.14, abs(x))) * f
    else:
        f = min(1.0, -front * 1.6)
        for sx in (-0.068, 0.068):
            d += 0.020 * gauss(x - sx, 0.052) * gauss(z - 0.935, 0.052) * f
        d -= 0.007 * gauss(x, 0.012) * smoothstep(1.00, 1.08, z) * (1 - smoothstep(1.36, 1.44, z)) * f
        d -= 0.010 * gauss(x, 0.010) * smoothstep(0.90, 0.93, z) * (1 - smoothstep(0.96, 1.0, z)) * f
        for sx in (-0.078, 0.078):
            d += 0.008 * gauss(x - sx, 0.035) * gauss(z - 1.36, 0.05) * f
    return d


def torso_point(z, phi, offset=0.0):
    """Surface point of the torso at height z and azimuth phi (0 = front, +pi/2 = left)."""
    w = catmull(TORSO, z, 1)
    f = catmull(TORSO, z, 2)
    b = catmull(TORSO, z, 3)
    cy = catmull(TORSO, z, 4)
    e = catmull(TORSO, z, 5)
    s, c = math.sin(phi), math.cos(phi)
    x = math.copysign(abs(s) ** (2 / e), s) * w
    ry = f if c > 0 else b
    y = -math.copysign(abs(c) ** (2 / e), c) * ry
    bump = torso_bumps(x, z, c) + offset
    n = Vector((s / max(w, 1e-3), -c / max(ry, 1e-3), 0)).normalized()
    return Vector((x, y + cy, z)) + n * bump


def torso_normal(z, phi):
    e = 1e-3
    du = torso_point(z, phi + 0.01) - torso_point(z, phi - 0.01)
    dv = torso_point(z + e * 4, phi) - torso_point(z - e * 4, phi)
    return du.cross(dv).normalized()


def torso_weights(p):
    z, x = p.z, p.x
    chain = [("pelvis", 1.040, 0.045), ("spine_01", 1.140, 0.045), ("spine_02", 1.262, 0.050),
             ("spine_03", 1.500, 0.022), ("neck_01", 9.0, 0.0)]
    w = {"pelvis": 1.0}
    for i in range(1, len(chain)):
        bz, hw = chain[i - 1][1], chain[i - 1][2]
        t = smoothstep(bz - hw, bz + hw, z)
        w = mix_weights(w, {chain[i][0]: 1.0}, t)
    side = "l" if x >= 0 else "r"
    ax = abs(x)
    # clavicle / shoulder
    k = smoothstep(0.045, 0.13, ax) * smoothstep(1.34, 1.43, z)
    if k > 0:
        w = mix_weights(w, {"clavicle_" + side: 0.82, "spine_03": 0.18}, k * 0.85)
    S = mx(J["upperarm"], side)
    d = math.sqrt((p.x - S.x) ** 2 * 1.0 + (p.z - S.z) ** 2 * 1.0 + (p.y - S.y) ** 2 * 0.25)
    k = smoothstep(0.125, 0.04, d)
    if k > 0:
        w = mix_weights(w, {"shoulder_half_" + side: 0.55, "upperarm_" + side: 0.15, "clavicle_" + side: 0.30},
                        k * 0.9)
    # hips
    if z < 1.01:
        k = smoothstep(1.01, 0.90, z) * smoothstep(0.012, 0.075, ax)
        w = mix_weights(w, {"hip_half_" + side: 0.72, "thigh_" + side: 0.28}, k * 0.9)
    return normalize_weights(w)


def torso_zlist(cfg):
    ph = cfg["patch"][1]
    lo, hi = PATCH_Z
    step = 0.030 / cfg["ring_scale"]

    def seq(a, b):
        n = max(1, int(round((b - a) / step)))
        return [a + (b - a) * i / n for i in range(n + 1)]

    zs = seq(0.905, 1.140)[:-1] + seq(1.140, lo)[:-1] + [lo + (hi - lo) * i / ph for i in range(ph + 1)]
    zs += [1.474, 1.490, NECK_TOP_Z] if cfg["ring_scale"] > 0.5 else [1.484, NECK_TOP_Z]
    return zs


def build_torso(M, cfg):
    N = cfg["torso"]
    zs = torso_zlist(cfg)
    rings = []
    for z in zs:
        ring = []
        for j in range(N):
            p = torso_point(z, 2 * math.pi * j / N)
            ring.append(M.v(p, torso_weights(p), region="torso"))
        rings.append(ring)
    pw, ph = cfg["patch"]
    r0 = zs.index(PATCH_Z[0]) if PATCH_Z[0] in zs else min(range(len(zs)), key=lambda i: abs(zs[i] - PATCH_Z[0]))
    patches = {}
    for side, center in (("l", N // 4), ("r", 3 * N // 4)):
        c0 = center - pw // 2
        if side == "r":
            c0 = center - (pw - pw // 2)
        patches[side] = (c0, r0)
    removed = set()
    for side, (c0, rr) in patches.items():
        for i in range(rr, rr + ph):
            for j in range(c0, c0 + pw):
                removed.add((i, j % N))
    # faces (seam at the back centre)
    rect = UV_SUIT["torso"]
    seam = N // 2
    fr = [(k / N) for k in range(N + 1)]
    z0, z1 = zs[0], zs[-1]
    for i in range(len(zs) - 1):
        for j in range(N):
            if (i, j) in removed:
                continue
            j1 = (j + 1) % N
            k = (j - seam) % N
            u0, u1 = fr[k], fr[k] + 1.0 / N
            v0, v1 = (zs[i] - z0) / (z1 - z0), (zs[i + 1] - z0) / (z1 - z0)
            M.f([rings[i][j], rings[i][j1], rings[i + 1][j1], rings[i + 1][j]],
                [rect.at(u0, v0), rect.at(u1, v0), rect.at(u1, v1), rect.at(u0, v1)], SUIT, "torso")
    holes = {}
    for side, (c0, rr) in patches.items():
        loop = []
        for j in range(c0, c0 + pw):
            loop.append(rings[rr][j % N])
        for i in range(rr, rr + ph):
            loop.append(rings[i][(c0 + pw) % N])
        for j in range(c0 + pw, c0, -1):
            loop.append(rings[rr + ph][j % N])
        for i in range(rr + ph, rr, -1):
            loop.append(rings[i][c0 % N])
        holes[side] = loop
    return rings, holes


# ---------------------------------------------------------------- legs
LEG = [
    # z,     cx,    cy,     rx,    ry
    (0.135, 0.100, 0.0185, 0.0300, 0.0330),
    (0.200, 0.100, 0.0180, 0.0320, 0.0355),
    (0.300, 0.0995, 0.0140, 0.0430, 0.0490),
    (0.390, 0.099, 0.0090, 0.0500, 0.0575),
    (0.470, 0.0975, -0.0050, 0.0465, 0.0500),
    (0.515, 0.096, -0.0130, 0.0490, 0.0520),
    (0.565, 0.096, -0.0100, 0.0500, 0.0520),
    (0.660, 0.095, -0.0070, 0.0600, 0.0660),
    (0.760, 0.094, -0.0030, 0.0700, 0.0775),
    (0.840, 0.089, 0.0030, 0.0720, 0.0850),
    (0.880, 0.084, 0.0060, 0.0710, 0.0870),
]


def leg_weights(p, side):
    z = p.z
    w = {"thigh_" + side: 1.0}
    k = smoothstep(0.80, 0.93, z)
    w = mix_weights(w, {"hip_half_" + side: 0.6, "thigh_" + side: 0.4}, k)
    k = smoothstep(0.62, 0.70, z) * (1 - smoothstep(0.78, 0.86, z))
    w = mix_weights(w, {"thigh_twist_" + side: 1.0}, k * 0.5)
    zk = J["calf"].z
    k = smoothstep(zk + 0.055, zk - 0.055, z)
    w = mix_weights(w, {"calf_" + side: 1.0}, k)
    h = max(0.0, 1 - abs(z - zk) / 0.085)
    front = smoothstep(J["calf"].y + 0.020, J["calf"].y - 0.030, p.y)
    w = mix_weights(w, {"knee_half_" + side: 1.0}, min(1.0, h * 1.35) * (0.30 + 0.60 * front))
    k = smoothstep(0.16, 0.08, z)
    w = mix_weights(w, {"foot_" + side: 1.0}, k)
    return normalize_weights(w)


def leg_bumps(side, z, dx, dy):
    """radial extra along direction (dx,dy) (unit)."""
    front = -dy
    d = 0.0
    d += 0.006 * gauss(z - 0.515, 0.022) * max(0, front) ** 3          # patella
    d += 0.009 * gauss(z - 0.395, 0.060) * max(0, -front) ** 2         # calf
    d += 0.004 * gauss(z - 0.70, 0.09) * max(0, front) ** 2            # quadriceps
    d -= 0.004 * gauss(z - 0.505, 0.02) * max(0, -front) ** 2          # popliteal
    return d


def build_legs(M, cfg, rings):
    N = cfg["torso"]
    bottom = rings[0]
    nc = cfg["crotch"]
    crotch = []
    pb, pf = M.co[bottom[N // 2]], M.co[bottom[0]]
    for i in range(nc):
        t = (i + 1) / (nc + 1)          # from back to front
        p = pb.lerp(pf, t)
        p.z = 0.905 - 0.040 * math.sin(math.pi * t) ** 0.7
        p.x = 0.0
        w = normalize_weights({"pelvis": 0.40, "hip_half_l": 0.30, "hip_half_r": 0.30})
        crotch.append(M.v(p, w, region="crotch"))
    for side in ("l", "r"):
        if side == "l":
            half = [bottom[j] for j in range(N // 2, -1, -1)]          # back -> left -> front
            loop = half + crotch[::-1]                                  # then front -> back
        else:
            half = [bottom[j % N] for j in range(N, N // 2 - 1, -1)]   # front -> right -> back
            loop = half + crotch                                        # then back -> front
        n = len(loop)
        sign = 1 if side == "l" else -1
        c0 = centroid(M, loop)
        ang0 = [math.atan2(M.co[i].y - c0.y, M.co[i].x - c0.x) for i in loop]
        # unwrap the angles (they must be monotonically decreasing: clockwise seen from above)
        for k in range(1, n):
            while ang0[k] > ang0[k - 1]:
                ang0[k] -= 2 * math.pi
        uni = [ang0[0] - 2 * math.pi * k / n for k in range(n)]
        shift = sum(a - u for a, u in zip(ang0, uni)) / n
        uni = [u + shift for u in uni]
        step = 0.036 / cfg["ring_scale"]
        zs = []
        z = 0.855
        while z > 0.135 + step * 0.6:
            zs.append(z)
            near_knee = abs(z - 0.515) < 0.09
            z -= step * (0.55 if near_knee else 1.0)
        zs.append(0.135)
        leg_rings = [loop]
        for zi, z in enumerate(zs):
            cx = catmull(LEG, z, 1) * sign
            cy = catmull(LEG, z, 2)
            rx = catmull(LEG, z, 3)
            ry = catmull(LEG, z, 4)
            blend = smoothstep(0.0, 1.0, min(1.0, (zi + 1) / max(3.0, 5 * cfg["ring_scale"])))
            ring = []
            for k in range(n):
                a = ang0[k] * (1 - blend) + uni[k] * blend
                dx, dy = math.cos(a), math.sin(a)
                r = 1.0 / math.sqrt((dx / rx) ** 2 + (dy / ry) ** 2)
                r += leg_bumps(side, z, dx, dy)
                p = Vector((cx + dx * r, cy + dy * r, z))
                if zi == 0:
                    # ease from the pelvis outline so the glute fold stays smooth
                    q = M.co[loop[k]].copy()
                    q.z = z
                    p = p.lerp(q, 0.30)
                ring.append(M.v(p, leg_weights(p, side), region="leg_" + side))
            leg_rings.append(ring)
        # UV: seam on the inner side (front->crotch transition)
        inner = min(range(n), key=lambda k: math.cos(uni[k]) * sign)
        leg_rings = [r[inner:] + r[:inner] for r in leg_rings]
        loft(M, leg_rings, UV_SUIT["leg_" + side], SUIT, "leg_" + side)


# ---------------------------------------------------------------- arms
def arm_path(side):
    S = mx(J["upperarm"], side)
    E = mx(J["lowerarm"], side)
    W = mx(J["hand"], side)
    return S, E, W, (E - S).length, (W - E).length


def arm_point(side, s):
    S, E, W, lu, lf = arm_path(side)
    if s <= lu - 0.03:
        return S + (E - S).normalized() * s, (E - S).normalized()
    if s >= lu + 0.03:
        return E + (W - E).normalized() * (s - lu), (W - E).normalized()
    a = S + (E - S).normalized() * (lu - 0.03)
    b = E + (W - E).normalized() * 0.03
    t = (s - (lu - 0.03)) / 0.06
    p = a.lerp(E, t).lerp(E.lerp(b, t), t)
    d = ((E - a).lerp(b - E, t)).normalized()
    return p, d


# s, rx (around "x" = front/back...), ry
ARM = [
    (0.020, 0.0560, 0.0560),
    (0.055, 0.0525, 0.0510),
    (0.105, 0.0430, 0.0440),
    (0.160, 0.0405, 0.0425),
    (0.215, 0.0370, 0.0385),
    (0.262, 0.0325, 0.0330),
    (0.288, 0.0335, 0.0325),
    (0.318, 0.0370, 0.0355),
    (0.360, 0.0375, 0.0350),
    (0.420, 0.0320, 0.0290),
    (0.490, 0.0265, 0.0215),
    (0.525, 0.0250, 0.0185),
    (0.545, 0.0265, 0.0180),
]


def arm_weights(p, side, s):
    S, E, W, lu, lf = arm_path(side)
    up, ut, lo, lt = "upperarm_" + side, "upperarm_twist_" + side, "lowerarm_" + side, "lowerarm_twist_" + side
    w = {up: 1.0}
    k = smoothstep(0.075, -0.005, s)
    w = mix_weights(w, {"shoulder_half_" + side: 0.62, "clavicle_" + side: 0.18, up: 0.20}, k)
    k = smoothstep(0.02, 0.06, s) * (1 - smoothstep(0.10, 0.22, s))
    w = mix_weights(w, {ut: 1.0}, k * 0.75)
    k = smoothstep(lu - 0.050, lu + 0.050, s)
    w = mix_weights(w, {lo: 1.0}, k)
    h = max(0.0, 1 - abs(s - lu) / 0.062)
    w = mix_weights(w, {"elbow_half_" + side: 1.0}, h * 0.55)
    k = smoothstep(lu + 0.07, lu + 0.19, s)
    w = mix_weights(w, {lt: 1.0}, k * 0.9)
    total = lu + lf
    k = smoothstep(total - 0.020, total + 0.022, s)
    w = mix_weights(w, {"hand_" + side: 1.0}, k)
    return normalize_weights(w)


def build_arm(M, cfg, hole, side, mat, rect, s_end, part, cap_s=None):
    """Loft from the torso arm-hole out to distance s_end along the arm. Returns the last ring.

    With cap_s the faces up to that distance are suit fabric (rounded sleeveless armhole)."""
    S, E, W, lu, lf = arm_path(side)
    n = len(hole)
    f, sdir, nn = hand_frame()
    sdir = mx(sdir, side)
    d0 = (E - S).normalized()
    x0 = Vector((0, 0, 1)) - d0 * d0.z
    x0.normalize()
    y0 = d0.cross(x0)
    c = centroid(M, hole)
    ang = [math.atan2((M.co[i] - c).dot(y0), (M.co[i] - c).dot(x0)) for i in hole]
    for k in range(1, n):
        while ang[k] < ang[k - 1]:
            ang[k] += 2 * math.pi
    uni = [2 * math.pi * k / n for k in range(n)]
    shift = sum(a - u for a, u in zip(ang, uni)) / n
    uni = [u + shift for u in uni]
    step = 0.030 / cfg["ring_scale"]
    ss = []
    s = 0.022
    if cap_s:
        ss = [0.022, cap_s]
        s = cap_s + step
    while s < s_end - step * 0.6:
        ss.append(s)
        near = abs(s - lu) < 0.075
        s += step * (0.5 if near else 1.0)
    ss.append(s_end)
    rings = [list(hole)]
    total = lu + lf
    for i, s in enumerate(ss):
        p, d = arm_point(side, s)
        # frame: x starts "up", rotates to the index/thumb direction at the wrist
        xa = Vector((0, 0, 1))
        xa = (xa - d * xa.dot(d)).normalized()
        xb = (sdir - d * sdir.dot(d)).normalized()
        tw = smoothstep(lu - 0.02, total - 0.02, s)
        x = xa.lerp(xb, tw).normalized()
        y = d.cross(x)
        rx = catmull(ARM, s, 1)
        ry = catmull(ARM, s, 2)
        blend = smoothstep(0.0, 1.0, min(1.0, (i + 1) / max(2.0, 3.5 * cfg["ring_scale"])))
        ring = []
        for k in range(n):
            a = ang[k] * (1 - blend) + uni[k] * blend
            dx, dy = math.cos(a), math.sin(a)
            r = 1.0 / math.sqrt((dx / rx) ** 2 + (dy / ry) ** 2)
            v = x * dx + y * dy
            # anatomy: biceps (front), triceps (back), elbow point (back)
            front = -v.y
            r += 0.0045 * gauss(s - 0.165, 0.05) * max(0, front) ** 2
            r += 0.003 * gauss(s - 0.12, 0.05) * max(0, -front) ** 2
            r += 0.006 * gauss(s - lu, 0.018) * max(0, -front) ** 4
            r -= 0.004 * gauss(s - lu, 0.020) * max(0, front) ** 3
            q = p + v * r
            if i == 0:
                # keep the first ring close to the hole so the armpit does not pinch
                h = M.co[hole[k]]
                q = q.lerp(h + d * 0.022, 0.35)
            ring.append(M.v(q, arm_weights(q, side, s), region=part, s=s))
        rings.append(ring)
    # UV seam on the inner side (toward the body)
    inner_dir = Vector((-1 if side == "l" else 1, 0, -0.6)).normalized()
    p1, d1 = arm_point(side, 0.16)
    seam = max(range(n), key=lambda k: (M.co[rings[len(rings) // 2][k]] - p1).normalized().dot(inner_dir))
    rings = [r[seam:] + r[:seam] for r in rings]
    if cap_s:
        ci = ss.index(cap_s) + 1
        loft(M, rings[:ci + 1], UV_SUIT["sleeve_extra"].sub(0.0, 0.55, 1.0, 0.98), SUIT, "cap_l")
        loft(M, rings[ci:], rect, mat, part)
        # raised hem around the armhole
        ring = rings[ci]
        p, d = arm_point(side, cap_s)
        hems = []
        for off, out in ((-0.006, 0.0005), (-0.003, 0.0038), (0.004, 0.0034), (0.006, 0.0004)):
            hems.append([M.v(M.co[i] + d * off + (M.co[i] - p - d * (M.co[i] - p).dot(d)).normalized() * out,
                             M.w[i], region="hem_l") for i in ring])
        loft(M, hems, UV_SUIT["sleeve_extra"].sub(0.45, 0.02, 1.0, 0.5), SUIT, "hem_l", smooth=False)
    else:
        loft(M, rings, rect, mat, part)
    return rings[-1]


# ---------------------------------------------------------------- organic left hand
def palm_layout(cfg):
    """Parameters of the knuckle boundary for the LOD: (segments per finger, has side mids)."""
    seg = cfg["finger"]
    if seg >= 8:
        return 2, True
    if seg >= 6:
        return 1, True
    return 1, False


def build_hand_skin(M, cfg, wrist_ring, side="l"):
    f, s, n = hand_frame()
    s, n, f = mx(s, side), mx(n, side), mx(f, side)
    hd = mx(J["hand"], side)
    yaxis = f.cross(s).normalized()          # equals +n for the left hand
    ysign = 1.0 if yaxis.dot(n) > 0 else -1.0
    per, mids = palm_layout(cfg)
    ncols = 4 * per + 1
    fingers = finger_chain(side)
    # knuckle boundary positions
    s_edges = [0.0405, 0.0195, 0.0000, -0.0195, -0.0400]
    f_edges = [0.0845, 0.0905, 0.0900, 0.0825, 0.0720]
    s_mid = [FINGERS[i][1][1] for i in range(4)]
    f_mid = [FINGERS[i][1][0] for i in range(4)]
    col_s, col_f = [], []
    for k in range(4):
        col_s.append(s_edges[k])
        col_f.append(f_edges[k])
        if per == 2:
            col_s.append(s_mid[k])
            col_f.append(f_mid[k] + 0.004)
    col_s.append(s_edges[4])
    col_f.append(f_edges[4])

    def P(fa, sa, na):
        return hd + f * fa + s * sa + n * na

    def hw(fa):
        k = smoothstep(-0.020, 0.022, fa)
        return normalize_weights(mix_weights({"lowerarm_twist_" + side: 1.0}, {"hand_" + side: 1.0}, k))

    def knuckle_w(fa, finger):
        base = {"hand_" + side: 1.0}
        if finger is None:
            return base
        return normalize_weights(mix_weights(base, {finger + "_01_" + side: 1.0}, smoothstep(0.066, 0.096, fa) * 0.55))

    names = ["index", "middle", "ring", "pinky"]
    thick = [0.0098, 0.0100, 0.0095, 0.0085]
    dorsal, palmar = [], []
    for c in range(ncols):
        k = min(3, c // per)
        finger = names[k]
        t = thick[k] * (0.82 if (per == 2 and c % 2 == 0) or per == 1 else 1.0)
        dorsal.append(M.v(P(col_f[c], col_s[c], -t * ysign * 1.0 if False else -t),
                          knuckle_w(col_f[c], finger), region="palm", nside=-1))
        palmar.append(M.v(P(col_f[c] - 0.003, col_s[c], t * 0.95),
                          knuckle_w(col_f[c], finger), region="palm", nside=1))
    mid = []
    for k in range(5):
        fa = f_edges[k] - 0.004
        mid.append(M.v(P(fa, s_edges[k], 0.0), knuckle_w(fa, names[min(k, 3)]), region="web"))
    if mids:
        outer = [mid[0]] + palmar + [mid[4]] + dorsal[::-1]
    else:
        outer = palmar + dorsal[::-1]
    N = cfg["palm"]
    assert len(outer) == N, (len(outer), N)
    # palm rings: stations along f with (half width, dorsal, palmar, s centre)
    stations = [(0.016, 0.0295, 0.0170, 0.0185, 0.001), (0.034, 0.0355, 0.0160, 0.0200, 0.002),
                (0.052, 0.0395, 0.0145, 0.0170, 0.001), (0.068, 0.0410, 0.0125, 0.0130, 0.000)]
    if cfg["ring_scale"] < 0.55:
        stations = [stations[0], stations[2]]
    elif cfg["ring_scale"] < 0.8:
        stations = [stations[0], stations[1], stations[3]]
    # ring angles from the knuckle boundary (angle measured from +s toward +yaxis)
    kc = P(0.086, 0.0, 0.0)
    ang = []
    for i in outer:
        v = M.co[i] - kc
        ang.append(math.atan2(v.dot(yaxis) / 0.012, v.dot(s) / 0.040))
    for k in range(1, N):
        while ang[k] < ang[k - 1] - 1e-9:
            ang[k] += 2 * math.pi
    # wrist ring rotated so that its vertices line up with the palm order
    wc = centroid(M, wrist_ring)
    wang = [math.atan2((M.co[i] - wc).dot(yaxis) / 0.019, (M.co[i] - wc).dot(s) / 0.027) for i in wrist_ring]
    best = min(range(N), key=lambda r: sum(math.cos(wang[(k + r) % N] - ang[k]) * -1 for k in range(N)))
    wrist = wrist_ring[best:] + wrist_ring[:best]
    rings = [wrist]
    for fa, wdt, dd, pp, sc in stations:
        ring = []
        for k in range(N):
            a = ang[k]
            ca, sa = math.cos(a), math.sin(a)
            sx = math.copysign(abs(ca) ** 0.8, ca) * wdt + sc
            is_palm = sa * ysign > 0
            depth = pp if is_palm else dd
            ny = math.copysign(abs(sa) ** 0.7, sa) * depth
            # thenar eminence bulge
            if is_palm and ca > 0.2:
                ny += ysign * 0.006 * gauss(fa - 0.030, 0.022) * ca
            p = P(fa, sx, 0.0) + yaxis * ny
            ring.append(M.v(p, hw(fa), region="palm", nside=1 if is_palm else -1))
        rings.append(ring)
    rings.append(outer)
    # thumb opening: a patch on the thumb/palm side between two palm rings
    cols = 2 if cfg["finger"] >= 6 else 1
    rows = 2 if cfg["finger"] >= 8 else 1
    k0 = min(range(N), key=lambda k: abs(math.atan2(math.sin(ang[k] - 0.55 * ysign), math.cos(ang[k] - 0.55 * ysign))))
    c0 = (k0 - cols // 2 - (0 if cols == 2 else 0)) % N
    r0 = 1
    r0 = min(r0, len(rings) - 2 - rows)
    removed = {(r0 + i, (c0 + j) % N) for i in range(rows) for j in range(cols)}
    rect = UV_SKIN["palm"]
    vf = [0.0] + [st[0] / 0.09 for st in stations] + [1.0]
    for i in range(len(rings) - 1):
        for j in range(N):
            if (i, j) in removed:
                continue
            j1 = (j + 1) % N
            M.f([rings[i][j], rings[i][j1], rings[i + 1][j1], rings[i + 1][j]],
                [rect.at(j / N, vf[i]), rect.at((j + 1) / N, vf[i]), rect.at((j + 1) / N, vf[i + 1]),
                 rect.at(j / N, vf[i + 1])], SKIN, "palm")
    hole = [rings[r0][(c0 + j) % N] for j in range(cols)]
    hole += [rings[r0 + i][(c0 + cols) % N] for i in range(rows)]
    hole += [rings[r0 + rows][(c0 + j) % N] for j in range(cols, 0, -1)]
    hole += [rings[r0 + i][c0] for i in range(rows, 0, -1)]
    # fingers
    frect = UV_SKIN["fingers"]
    for k, name in enumerate(names):
        cl = per
        if mids:
            base = [mid[k]] + [palmar[k * per + i] for i in range(per + 1)] + [mid[k + 1]] + \
                   [dorsal[k * per + i] for i in range(per, -1, -1)]
        else:
            base = [palmar[k * per + i] for i in range(per + 1)] + [dorsal[k * per + i] for i in range(per, -1, -1)]
        radius = FINGERS[k][3]
        build_finger(M, cfg, base, fingers[name], radius, name, side, s, yaxis,
                     frect.sub(k * 0.25 + 0.004, 0.0, k * 0.25 + 0.246, 1.0), SKIN)
    build_finger(M, cfg, hole, fingers["thumb"], THUMB_RADIUS, "thumb", side, s, yaxis, UV_SKIN["thumb"], SKIN,
                 thumb=True)


def build_finger(M, cfg, base, pts, radius, name, side, s, yaxis, rect, mat, thumb=False):
    """Organic finger loft from a base loop along joint positions pts (4 points)."""
    n = len(base)
    d0 = (pts[1] - pts[0]).normalized()

    def frame(d):
        x = (s - d * s.dot(d)).normalized()
        y = d.cross(x).normalized()
        if y.dot(yaxis - d * yaxis.dot(d)) < 0:
            pass
        return x, y

    c = centroid(M, base)
    x, y = frame(d0)
    ang = [math.atan2((M.co[i] - c).dot(y), (M.co[i] - c).dot(x)) for i in base]
    for k in range(1, n):
        while ang[k] < ang[k - 1] - 1e-9:
            ang[k] += 2 * math.pi
    uni = [2 * math.pi * k / n for k in range(n)]
    shift = sum(a - u for a, u in zip(ang, uni)) / n
    uni = [u + shift for u in uni]
    lengths = [(pts[i + 1] - pts[i]).length for i in range(3)]
    detail = cfg["finger"]
    stations = []   # (segment index, fraction, radius factor)
    if detail >= 8:
        stations = [(0, 0.22, 1.02), (0, 0.55, 0.93), (0, 0.84, 0.95), (1, 0.0, 1.0), (1, 0.18, 0.92),
                    (1, 0.62, 0.86), (1, 0.85, 0.87), (2, 0.0, 0.90), (2, 0.20, 0.83), (2, 0.58, 0.82),
                    (2, 0.82, 0.72)]
    elif detail >= 6:
        stations = [(0, 0.30, 1.0), (0, 0.82, 0.95), (1, 0.0, 1.0), (1, 0.55, 0.87), (2, 0.0, 0.90),
                    (2, 0.55, 0.82)]
    else:
        stations = [(0, 0.45, 0.96), (1, 0.0, 0.95), (2, 0.0, 0.88), (2, 0.6, 0.78)]
    if thumb:
        stations = [(i, t, r * (1.18 if i == 0 and t < 0.6 else 1.0)) for i, t, r in stations]
    bones = ["%s_0%d_%s" % (name, i + 1, side) for i in range(3)]

    def weights(seg, t):
        along = sum(lengths[:seg]) + t * lengths[seg]
        w = {("hand_" + side): 1.0}
        w = mix_weights(w, {bones[0]: 1.0}, smoothstep(-0.012, 0.012, along))
        j1 = lengths[0]
        w = mix_weights(w, {bones[1]: 1.0}, smoothstep(j1 - 0.0065, j1 + 0.0065, along))
        j2 = lengths[0] + lengths[1]
        w = mix_weights(w, {bones[2]: 1.0}, smoothstep(j2 - 0.0055, j2 + 0.0055, along))
        return normalize_weights(w)

    rings = [list(base)]
    for idx, (seg, t, rf) in enumerate(stations):
        d = (pts[seg + 1] - pts[seg]).normalized()
        if t == 0.0 and seg > 0:
            d = (d + (pts[seg] - pts[seg - 1]).normalized()).normalized()
        center = pts[seg].lerp(pts[seg + 1], t)
        x, y = frame(d)
        blend = min(1.0, (idx + 1) / 2.5)
        ring = []
        for k in range(n):
            a = ang[k] * (1 - blend) + uni[k] * blend
            r = radius * rf
            squash = 0.90
            v = x * (math.cos(a) * r) + y * (math.sin(a) * r * squash)
            p = center + v
            ring.append(M.v(p, weights(seg, t), region="finger", finger=name, seg=seg, t=t,
                            nside=1 if v.dot(yaxis) > 0 else -1))
        rings.append(ring)
    loft(M, rings, rect.sub(0, 0, 1, 0.82), mat, "finger_" + name)
    d = (pts[3] - pts[2]).normalized()
    tip_h = radius * 0.62
    last = rings[-1]
    c = centroid(M, last)
    height = max((pts[3] - c).dot(d), radius * 0.6)
    dome_cap(M, last, d, height, rect.sub(0, 0.83, 1, 1.0), mat, "finger_" + name,
             steps=1 if detail >= 6 else 0, w={bones[2]: 1.0}, region="fingertip", finger=name)


def build_body(M, cfg):
    rings, holes = build_torso(M, cfg)
    build_legs(M, cfg, rings)
    # left arm: skin from the shoulder to the wrist
    S, E, W, lu, lf = arm_path("l")
    wrist = build_arm(M, cfg, holes["l"], "l", SKIN, UV_SKIN["arm_l"], lu + lf - 0.004, "arm_l",
                      cap_s=0.050)
    build_hand_skin(M, cfg, wrist, "l")
    # right arm: suit sleeve ending just above the elbow (the forearm is cybernetic)
    S, E, W, lu, lf = arm_path("r")
    end = build_arm(M, cfg, holes["r"], "r", SUIT, UV_SUIT["arm_r"], lu - 0.035, "arm_r")
    c = M.v(centroid(M, end), M.w[end[0]], region="arm_r")
    fan_cap(M, end, c, UV_SUIT["sleeve_extra"].sub(0, 0, 0.4, 0.5), SUIT, "arm_r")
    return rings
