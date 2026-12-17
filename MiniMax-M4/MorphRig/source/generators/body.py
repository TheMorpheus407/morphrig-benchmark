"""Suit-clad body: torso, legs, arms and boot uppers.

The torso, both legs and both arm sleeves form ONE connected mesh (shared
vertices at the hip loops and the armholes) so that joints deform with real
topology instead of intersecting tubes.
"""
import math
import numpy as np
import skeleton_def as S
from meshlib import (loft, bridge, frame_ring, norm, lerp, smoothstep, blend_w, add_w,
                     normalize_weights, interp_table)
import uvatlas as A

NT = 32          # torso ring vertices
NARM = 16        # arm ring vertices
NLEG = 20        # leg ring vertices
NBOOT = 16

# z, cy, a (half width), bf (front depth), bb (back depth), exponent
TORSO = [
    (0.900, 0.012, 0.176, 0.100, 0.114, 2.25),
    (0.960, 0.010, 0.168, 0.098, 0.110, 2.25),
    (1.020, 0.010, 0.152, 0.096, 0.097, 2.30),
    (1.070, 0.010, 0.142, 0.093, 0.089, 2.30),
    (1.130, 0.010, 0.148, 0.098, 0.092, 2.35),
    (1.190, 0.011, 0.160, 0.108, 0.098, 2.40),
    (1.250, 0.012, 0.172, 0.118, 0.104, 2.45),
    (1.300, 0.013, 0.181, 0.124, 0.108, 2.45),
    (1.335, 0.014, 0.186, 0.122, 0.110, 2.45),
    (1.365, 0.015, 0.189, 0.117, 0.110, 2.40),   # armhole rows 9..13
    (1.397, 0.016, 0.192, 0.111, 0.110, 2.40),
    (1.429, 0.017, 0.195, 0.104, 0.109, 2.40),
    (1.461, 0.018, 0.193, 0.096, 0.106, 2.35),
    (1.490, 0.019, 0.180, 0.086, 0.098, 2.30),
    (1.508, 0.021, 0.132, 0.074, 0.086, 2.20),
    (1.522, 0.022, 0.088, 0.062, 0.070, 2.00),
]
ARMHOLE_ROWS = (9, 13)
TORSO_SEAM = 8            # back centre

# distance along the arm from the shoulder joint, rx (front/back), rz (up/down)
ARM = [
    (0.075, 0.060, 0.062),
    (0.130, 0.056, 0.057),
    (0.190, 0.052, 0.053),
    (0.235, 0.048, 0.048),
    (0.258, 0.046, 0.046),
    (0.280, 0.046, 0.046),
    (0.302, 0.046, 0.046),
    (0.325, 0.047, 0.046),
    (0.360, 0.045, 0.043),
    (0.420, 0.040, 0.038),
    (0.470, 0.036, 0.034),
    (0.510, 0.034, 0.031),
    (0.535, 0.034, 0.030),
]
ARM_END_R = 0.238         # right sleeve stops above the elbow (cyber forearm)

# z, cx, cy, rx, ry front, ry back
LEG = [
    (0.825, 0.098, 0.010, 0.086, 0.098, 0.112),
    (0.780, 0.098, 0.008, 0.084, 0.094, 0.106),
    (0.730, 0.098, 0.005, 0.080, 0.088, 0.094),
    (0.680, 0.098, 0.002, 0.074, 0.082, 0.082),
    (0.630, 0.098, 0.000, 0.068, 0.077, 0.072),
    (0.585, 0.098, -0.002, 0.062, 0.072, 0.067),
    (0.555, 0.098, -0.004, 0.058, 0.068, 0.064),
    (0.530, 0.098, -0.006, 0.056, 0.067, 0.061),
    (0.505, 0.098, -0.008, 0.055, 0.068, 0.059),
    (0.480, 0.098, -0.006, 0.054, 0.064, 0.058),
    (0.455, 0.098, -0.003, 0.053, 0.059, 0.060),
    (0.420, 0.098, 0.000, 0.053, 0.055, 0.064),
    (0.375, 0.098, 0.004, 0.053, 0.051, 0.068),
    (0.325, 0.097, 0.008, 0.049, 0.047, 0.065),
    (0.275, 0.096, 0.011, 0.044, 0.043, 0.056),
    (0.235, 0.095, 0.013, 0.040, 0.041, 0.047),
    (0.200, 0.095, 0.015, 0.038, 0.040, 0.043),
]
LEG_A0 = {"l": 216.0, "r": 36.0}     # world azimuth of loop vertex 0
LEG_SEAM = {"l": 18, "r": 8}

# boot profile: (B_y, B_z, T_y, T_z, half width, x centre) - B = sole/back, T = instep/front
BOOT = [
    (0.068, 0.215, -0.030, 0.215, 0.046, 0.095),
    (0.066, 0.170, -0.032, 0.170, 0.043, 0.095),
    (0.066, 0.130, -0.034, 0.130, 0.041, 0.095),
    (0.068, 0.095, -0.036, 0.100, 0.041, 0.095),
    (0.071, 0.060, -0.040, 0.085, 0.042, 0.095),
    (0.066, 0.022, -0.045, 0.072, 0.044, 0.095),
    (0.040, 0.007, -0.052, 0.066, 0.046, 0.096),
    (0.000, 0.006, -0.060, 0.060, 0.048, 0.097),
    (-0.045, 0.006, -0.072, 0.052, 0.050, 0.099),
    (-0.090, 0.006, -0.100, 0.045, 0.051, 0.101),
    (-0.125, 0.006, -0.128, 0.040, 0.049, 0.103),
    (-0.160, 0.006, -0.160, 0.034, 0.043, 0.106),
    (-0.188, 0.008, -0.186, 0.030, 0.032, 0.109),
    (-0.203, 0.012, -0.200, 0.026, 0.018, 0.111),
]


def torso_point(z, k, n=NT):
    cy, a, bf, bb, e = interp_table(TORSO, z)
    th = 2.0 * math.pi * k / n
    c, s = math.cos(th), math.sin(th)
    p = 2.0 / e
    x = a * math.copysign(abs(c) ** p, c)
    b = bb if s >= 0 else bf
    y = cy + b * math.copysign(abs(s) ** p, s)
    return np.array((x, y, z))


def spine_w(z):
    def seg(a, b, zz=z):
        return smoothstep(a, b, zz)
    return {
        "pelvis": 1.0 - seg(0.96, 1.06, z),
        "spine_01": seg(0.96, 1.06, z) * (1.0 - seg(1.14, 1.22, z)),
        "spine_02": seg(1.14, 1.22, z) * (1.0 - seg(1.27, 1.35, z)),
        "spine_03": seg(1.27, 1.35, z) * (1.0 - seg(1.50, 1.54, z)),
        "neck_01": seg(1.50, 1.54, z),
    }


def torso_w(p):
    x, y, z = p
    w = spine_w(z)
    cw = smoothstep(1.36, 1.47, z) * smoothstep(0.05, 0.14, abs(x)) * 0.75
    if cw > 0:
        s = "l" if x > 0 else "r"
        w = blend_w(w, {f"clavicle_{s}": 1.0}, cw)
    return w


def hip_w(p):
    x, y, z = p
    s = "l" if x >= 0 else "r"
    t = smoothstep(0.02, 0.12, abs(x))
    return blend_w({"pelvis": 1.0}, {f"hip_def_{s}": 0.5, f"thigh_{s}": 0.5}, 0.5 * t)


def leg_w(z, s):
    if z >= 0.80:
        t = smoothstep(0.80, 0.86, z)
        w = blend_w({f"thigh_{s}": 1.0}, {"pelvis": 0.6, f"hip_def_{s}": 0.4}, 0.5 * t)
        return w
    t = smoothstep(0.455, 0.555, z)
    return {f"thigh_{s}": t, f"calf_{s}": 1.0 - t}


def arm_w(sd, s):
    """weights along the arm; sd = distance from the shoulder joint"""
    w_sh = 1.0 - smoothstep(0.055, 0.135, sd)
    w_up = 1.0 - w_sh
    w_el = smoothstep(0.245, 0.315, sd)          # 0 upper arm, 1 forearm
    u = (sd - 0.28) / 0.255
    tw2 = smoothstep(0.45, 0.95, u)
    tw1 = smoothstep(0.15, 0.60, u) * (1.0 - tw2)
    low = max(0.0, 1.0 - tw1 - tw2)
    w = {}
    if w_sh > 0:
        w.update({f"clavicle_{s}": 0.35 * w_sh, f"shoulder_def_{s}": 0.45 * w_sh, "spine_03": 0.20 * w_sh})
    if w_up * (1.0 - w_el) > 0:
        w[f"upperarm_{s}"] = w_up * (1.0 - w_el)
    if w_up * w_el > 0:
        w[f"lowerarm_{s}"] = w_up * w_el * low
        w[f"lowerarm_twist_01_{s}"] = w_up * w_el * tw1
        w[f"lowerarm_twist_02_{s}"] = w_up * w_el * tw2
    return w


def boot_w(i, s):
    """i = boot ring index"""
    if i <= 2:
        return {f"calf_{s}": 1.0}
    if i == 3:
        return {f"calf_{s}": 0.75, f"foot_{s}": 0.25}
    if i == 4:
        return {f"calf_{s}": 0.45, f"foot_{s}": 0.55}
    if i == 5:
        return {f"calf_{s}": 0.15, f"foot_{s}": 0.85}
    if i <= 9:
        return {f"foot_{s}": 1.0}
    if i == 10:
        return {f"foot_{s}": 0.75, f"ball_{s}": 0.25}
    if i == 11:
        return {f"foot_{s}": 0.35, f"ball_{s}": 0.65}
    return {f"ball_{s}": 1.0}


def arm_path(side, sd):
    """point on the arm centre line at distance sd from the shoulder"""
    sh = np.array(S.SHOULDER)
    el = np.array(S.ELBOW)
    wr = np.array(S.WRIST)
    if sd <= S.UPPERARM_LEN:
        p = lerp(sh, el, sd / S.UPPERARM_LEN)
    else:
        p = lerp(el, wr, (sd - S.UPPERARM_LEN) / S.LOWERARM_LEN)
    return p if side == "l" else np.array((-p[0], p[1], p[2]))


def arm_ring(side, sd, rx, rz, n=NARM):
    c = arm_path(side, sd)
    ax = np.array((0.0, -1.0, 0.0))
    if side == "l":
        ay = -np.array(S.HAND_Z)
        phase = math.radians(45.0)
    else:
        ay = np.array(S.mirror(S.HAND_Z))
        phase = math.radians(225.0)
    return frame_ring(c, ax, ay, n, rx, rz, 2.0, phase)


def armhole_loop(side, reduced=False):
    """vertex indices (i, k) of the armhole boundary, counter-clockwise from outside.

    reduced=True is the LOD1/LOD2 variant: the thinned torso only has rows 5, 6 and 7 where the
    armhole is, so the loop has 12 vertices instead of 16 (the arm rings thin out to match).
    """
    if reduced:
        ia, ib, mids = 5, 7, (6,)
    else:
        ia, ib = ARMHOLE_ROWS
        mids = (ia + 1, ia + 2, ia + 3)
    out = []
    if side == "l":
        for k in (-2, -1, 0, 1, 2):
            out.append((ia, k % NT))
        for i in mids:
            out.append((i, 2))
        for k in (2, 1, 0, -1, -2):
            out.append((ib, k % NT))
        for i in reversed(mids):
            out.append((i, -2 % NT))
    else:
        for k in (14, 15, 16, 17, 18):
            out.append((ia, k))
        for i in mids:
            out.append((i, 18))
        for k in (18, 17, 16, 15, 14):
            out.append((ib, k))
        for i in reversed(mids):
            out.append((i, 14))
    return out


def build_body(geo, detail=1.0):
    """detail: 1.0 = LOD0, smaller values thin the rings for LOD1/LOD2."""
    isl_t = geo.island("torso", "Suit", "Body", A.rect("Suit", "torso"))
    isl_t.paint = "torso"
    rows = TORSO
    if detail < 0.75:
        keep = [0, 2, 4, 6, 8, 9, 11, 13, 14, 15]
        rows = [TORSO[i] for i in keep]
    rings = []
    for (z, *_rest) in rows:
        rings.append([torso_point(z, k) for k in range(NT)])
    ia, ib = ARMHOLE_ROWS
    if detail < 0.75:
        ia, ib = 5, 7
    skip = set()
    for i in range(ia, ib):
        for k in (-2, -1, 0, 1):
            skip.add((i, k % NT))
            skip.add((i, (k + 16) % NT))

    def w_torso(i, j, p):
        if rows[i][0] <= 0.91:
            return hip_w(p)
        return torso_w(p)

    idx = loft(isl_t, rings, weights=w_torso, skip=skip, uv_seam=TORSO_SEAM,
               param_u=[k * 360.0 / NT for k in range(NT + 1)],
               param_v=[r[0] for r in rows])

    # ---------------- legs ----------------
    crotch = [np.array((0.0, -0.045, 0.862)), np.array((0.0, 0.008, 0.850)), np.array((0.0, 0.060, 0.866))]
    crotch_idx = [geo.vert(c, {"pelvis": 0.8, "hip_def_l": 0.1, "hip_def_r": 0.1}) for c in crotch]
    for s in ("l", "r"):
        isl = geo.island(f"leg_{s}", "Suit", "Body", A.rect("Suit", f"leg_{s}"))
        isl.paint = "leg"
        if s == "l":
            loop = [idx[0][k % NT] for k in range(24, 24 + 17)] + [crotch_idx[2], crotch_idx[1], crotch_idx[0]]
        else:
            loop = [idx[0][k] for k in range(8, 25)] + [crotch_idx[0], crotch_idx[1], crotch_idx[2]]
        ring0 = [geo.verts[i] for i in loop]
        a0 = LEG_A0[s]
        leg_rows = LEG
        if detail < 0.75:
            leg_rows = [LEG[i] for i in (0, 2, 4, 6, 8, 10, 12, 14, 16)]
        rings = [ring0]
        wts = [[geo.weights[i] for i in loop]]
        sx = 1.0 if s == "l" else -1.0
        for ri, (z, cx, cy, rx, ryf, ryb) in enumerate(leg_rows):
            ring = []
            rw = []
            for j in range(NLEG):
                az = math.radians(a0 + 18.0 * j)
                c, sn = math.cos(az), math.sin(az)
                ry = ryb if sn >= 0 else ryf
                ring.append(np.array((sx * cx + rx * c, cy + ry * sn, z)))
                rw.append(leg_w(z, s))
            if ri == 0:
                # hip cap: blend out of the torso loop so the hip reads as one surface
                cap = []
                for j in range(NLEG):
                    p = lerp(ring0[j], ring[j], 0.5)
                    c0 = np.array((sx * cx, cy, p[2]))
                    out = norm(np.array((p[0] - c0[0], p[1] - c0[1], 0.0)))
                    cap.append(p + out * 0.004)
                ring = cap
                rw = [leg_w(0.86, s) for _ in range(NLEG)]
            rings.append(ring)
            wts.append(rw)
        loft(isl, rings, weights=wts, ring0_idx=loop, uv_seam=LEG_SEAM[s], flip=True,
             param_u=[(a0 + 18.0 * j) % 360.0 for j in range(NLEG + 1)],
             param_v=[0.90] + [r[0] for r in leg_rows])

    # ---------------- arms ----------------
    for s in ("l", "r"):
        isl = geo.island(f"arm_{s}", "Suit", "Body", A.rect("Suit", f"arm_{s}"))
        isl.paint = "arm"
        loop_ik = armhole_loop(s, reduced=detail < 0.75)
        loop = [idx[i][k] for (i, k) in loop_ik]
        narm = len(loop)                    # 16 at LOD0, 12 at LOD1/LOD2
        # round the square armhole and let the boundary follow the shoulder a little
        c_hole = np.mean(np.array([geo.verts[i] for i in loop]), axis=0)
        for vi in loop:
            geo.weights[vi] = add_w(geo.weights[vi], {f"shoulder_def_{s}": 0.25, f"upperarm_{s}": 0.15})
            p = geo.verts[vi]
            d = p - c_hole
            dist = np.linalg.norm(d)
            if dist > 1e-6:
                geo.verts[vi] = p + (d / dist * 0.060 - d) * 0.6
        ring0 = [geo.verts[i] for i in loop]
        arm_rows = ARM if s == "l" else [r for r in ARM if r[0] <= ARM_END_R + 1e-6]
        if detail < 0.75:
            arm_rows = [arm_rows[i] for i in range(0, len(arm_rows), 2)] + [arm_rows[-1]]
            arm_rows = sorted(set(arm_rows))
        rings = [ring0]
        wts = [[geo.weights[i] for i in loop]]
        prev = ring0
        for (sd, rx, rz) in arm_rows:
            ring = arm_ring(s, sd, rx, rz, narm)
            # deltoid cap: blend the first ring out of the armhole
            if len(rings) <= 2:
                t = 0.45 if len(rings) == 1 else 0.8
                c = arm_path(s, sd)
                cap = []
                for j in range(narm):
                    p = lerp(ring0[j], ring[j], t)
                    out = norm(p - c)
                    cap.append(p + out * (0.010 if len(rings) == 1 else 0.006))
                ring = cap
            rings.append(ring)
            wts.append([arm_w(sd, s) for _ in range(narm)])
            prev = ring
        # cuff: fold the last ring inward so the sleeve has thickness
        last = rings[-1]
        c = np.mean(np.array(last), axis=0)
        d = norm(arm_path(s, arm_rows[-1][0]) - arm_path(s, arm_rows[-1][0] - 0.02))
        lip = [c + (p - c) * 0.84 - d * 0.004 for p in last]
        lip2 = [c + (p - c) * 0.80 - d * 0.030 for p in last]
        rings.append(lip)
        wts.append([arm_w(arm_rows[-1][0], s) for _ in range(narm)])
        rings.append(lip2)
        wts.append([arm_w(arm_rows[-1][0], s) for _ in range(narm)])
        loft(isl, rings, weights=wts, ring0_idx=loop, uv_seam=2,
             param_u=[(45.0 + 360.0 * j / narm) % 360.0 for j in range(narm + 1)],
             param_v=[0.0] + [r[0] for r in arm_rows] + [arm_rows[-1][0] + 0.004, arm_rows[-1][0] + 0.03])

    # ---------------- boots ----------------
    for s in ("l", "r"):
        isl = geo.island(f"boot_{s}", "Suit", "Body", A.rect("Suit", f"boot_{s}"))
        isl.paint = "boot"
        m = (lambda p: p) if s == "l" else (lambda p: np.array((-p[0], p[1], p[2])))
        rings = []
        wts = []
        rows = BOOT
        if detail < 0.75:
            rows = [BOOT[i] for i in (0, 2, 3, 4, 5, 6, 8, 10, 12, 13)]
        # inner lip at the top of the shaft
        by, bz, ty, tz, hw, cx = rows[0]
        cyc = (by + ty) * 0.5
        ru = (by - ty) * 0.5
        lip = frame_ring(m(np.array((cx, cyc, bz + 0.004))), np.array((1.0, 0, 0)),
                         m(np.array((0.0, -1.0, 0.0))), NBOOT, hw * 0.86, ru * 0.86, 2.0,
                         math.radians(-90.0))
        rings.append(lip)
        wts.append([{f"calf_{s}": 1.0} for _ in range(NBOOT)])
        for i, (by, bz, ty, tz, hw, cx) in enumerate(rows):
            B = np.array((cx, by, bz))
            T = np.array((cx, ty, tz))
            c = (B + T) * 0.5
            u = norm(T - B)
            ru = np.linalg.norm(T - B) * 0.5
            ring = frame_ring(m(c), np.array((1.0, 0, 0)), m(u), NBOOT, hw, ru, 2.3, math.radians(-90.0))
            rings.append(ring)
            wts.append([boot_w(i, s) for _ in range(NBOOT)])
        loft(isl, rings, weights=wts, cap_end="fan", uv_seam=12,
             param_u=[(j * 360.0 / NBOOT - 90.0) % 360.0 for j in range(NBOOT + 1)],
             param_v=list(range(len(rings))))
    return geo
