"""MORPHRIG - head cage: designed quad topology fitted to the head sculpt.

Loops: 20-segment eyelid rings, 32-segment lip rings, 8-segment nostril rings, 22-segment ear rings.
Sculpt space (cm, y forward, z up, x = character left); converted to Blender space by the caller.
"""
import numpy as np
from mr_sdf import *
import mr_head_sculpt as HS
from mr_topo import Cage, mirror_x, subdivide, subdivide_tags, lap_matrix, smooth, vnormals

N = None
NC, NR = 20, 34
EYE = (7, 11, 4, 10); MOUTH = (17, 23, 0, 5); EAR = (9, 17, 13, 16); NOSTRIL = (15, 17, 1, 3)

COLS = {
 0: {4: (0, 0.6, 7.6), 5: (0, 1.4, 5.8), 6: (0, 1.6, 3.9), 7: (0, N, 2.2), 8: (0, N, 1.25), 9: (0, N, .35), 10: (0, N, -.6), 11: (0, N, -1.6), 12: (0, N, -2.5), 13: (0, N, -3.2), 14: (0, N, -3.75), 15: (0, 3.2, -4.25), 16: (0, 2.45, -4.62), 17: (0, 1.75, -5.0), 23: (0, N, -9.2), 24: (0, N, -10.3), 25: (0, .5, -11.4), 26: (0, -1.3, -11.7), 27: (0, -3.2, -11.5), 28: (0, -4.6, -11.9), 29: (0, -4.9, -13), 34: (0, -4.6, -18)},
 1: {13: (.36, N, -3.2), 14: (.40, N, -3.78), 15: (.34, 3.1, -4.33), 16: (.30, 2.4, -4.66), 17: (.32, 1.72, -5.0)},
 2: {4: (1.5, N, 7.55), 5: (1.35, N, 5.75), 6: (1.1, N, 3.85), 7: (.85, N, 2.2), 8: (.66, N, 1.25), 9: (.56, N, .3), 10: (.56, N, -.65), 11: (.62, N, -1.65), 12: (.70, N, -2.5), 13: (.78, N, -3.2), 14: (.84, N, -3.8), 15: (.76, 2.75, -4.33), 16: (.7, 2.2, -4.6), 17: (.74, 1.62, -4.98), 23: (1.25, N, -9.25), 24: (1.0, N, -10.35), 25: (.85, .3, -11.35), 26: (1.0, -1.3, -11.6), 27: (1.3, -3.2, -11.3), 28: (1.5, -4.8, -11.9), 29: (1.6, -5.2, -13), 34: (1.7, -5.0, -18)},
 3: {11: (.98, N, -1.72), 12: (1.12, N, -2.5), 13: (1.26, N, -3.25), 14: (1.42, N, -3.85), 15: (1.42, 2.2, -4.42), 16: (1.40, 1.85, -4.62), 17: (1.30, 1.45, -4.95)},
 4: {4: (3.3, N, 7.4), 5: (2.9, N, 5.6), 6: (2.35, N, 3.8), 7: (1.75, N, 2.35), 8: (1.42, N, 1.25), 9: (1.25, N, .05), 10: (1.25, N, -.9), 11: (1.47, N, -1.8), 12: (1.64, N, -2.55), 13: (1.80, N, -3.25), 14: (1.90, N, -3.9), 15: (1.92, 1.35, -4.4), 16: (1.92, 1.35, -4.75), 17: (2.0, 1.35, -5.1), 23: (2.5, N, -9.15), 24: (2.0, N, -10.3), 25: (1.75, -.3, -11.2), 26: (2.0, -1.8, -11.2), 27: (2.5, -3.6, -10.8), 28: (2.9, -5.4, -11.6), 29: (3.0, -6.0, -12.8), 34: (3.1, -6.0, -18)},
 5: {4: (4.1, N, 7.3), 5: (3.7, N, 5.55), 6: (3.1, N, 3.85), 7: (2.55, N, 2.55), 11: (2.15, N, -2.05), 12: (2.35, N, -2.8), 13: (2.55, N, -3.5), 14: (2.7, N, -4.1), 15: (2.8, N, -4.55), 16: (2.9, N, -4.95), 17: (3.05, N, -5.35), 18: (3.45, N, -5.85), 19: (3.72, N, -6.45), 20: (3.8, N, -7.1), 21: (3.72, N, -7.8), 22: (3.45, N, -8.45), 23: (3.05, N, -9.05), 24: (2.6, N, -10.1), 25: (2.4, -.8, -10.9), 26: (2.7, -2.3, -10.8), 27: (3.1, -4, -10.5), 28: (3.4, -5.9, -11.4), 29: (3.55, -6.5, -12.6), 34: (3.65, -6.6, -18)},
 7: {4: (5.4, N, 6.9), 5: (5.1, N, 5.4), 6: (4.5, N, 3.9), 7: (4.0, N, 2.75), 11: (3.75, N, -2.2), 12: (3.95, N, -2.95), 13: (4.15, N, -3.65), 14: (4.3, N, -4.25), 15: (4.45, N, -4.75), 16: (4.55, N, -5.2), 17: (4.65, N, -5.65), 18: (4.85, N, -6.15), 19: (4.95, N, -6.65), 20: (4.9, N, -7.2), 21: (4.75, N, -7.75), 22: (4.5, N, -8.3), 23: (4.2, N, -8.8), 24: (3.8, N, -9.5), 25: (3.55, -2.2, -10.2), 26: (3.7, -3.6, -10.1), 27: (3.9, -5.2, -10.2), 28: (4.0, -6.9, -11.1), 29: (4.1, -7.3, -12.3), 34: (4.2, -7.6, -18)},
 10: {4: (6.9, -2.9, 6.5), 5: (6.8, -2.4, 5.2), 6: (6.5, -1.9, 3.8), 7: (5.95, -1.1, 2.55), 8: (5.85, -.95, 1.35), 9: (5.8, -1.0, .15), 10: (5.7, -.9, -.95), 11: (5.55, -.75, -2.0), 12: (5.75, -1.2, -2.7), 14: (5.95, -1.9, -4.0), 17: (6.0, -2.9, -5.6), 20: (5.8, -3.6, -7.0), 23: (5.2, -4.2, -8.4), 24: (4.95, -4.4, -9.0), 25: (4.75, -4.8, -9.4), 26: (4.6, -5.6, -9.6), 27: (4.5, -6.6, -10.0), 28: (4.4, -7.8, -10.8), 29: (4.4, -8.3, -12), 34: (4.6, -8.7, -18)},
 13: {4: (7.8, -6.0, 6.3), 5: (7.9, -5.8, 5.1), 6: (7.9, -5.8, 3.9), 7: (7.8, -5.9, 2.8), 8: (7.7, -6.2, 1.8), 9: (7.6, -6.5, .9), 17: (6.9, -6.5, -4.2), 20: (6.4, -6.4, -6.0), 23: (5.6, -6.6, -7.6), 25: (5.0, -7.2, -8.8), 28: (4.5, -8.9, -10.8), 34: (4.75, -9.8, -18)},
 16: {4: (7.5, -10.5, 6.4), 6: (7.8, -10.2, 3.9), 7: (7.8, -10.0, 2.8), 8: (7.7, -9.7, 1.8), 9: (7.6, -9.5, .9), 17: (6.4, -9.1, -4.2), 20: (5.4, -10, -6.0), 23: (4.8, -10.4, -7.7), 28: (4.5, -10.8, -11), 34: (4.8, -11.4, -18)},
 18: {4: (4.5, -14.2, 6.6), 7: (4.9, -15.1, 2.8), 9: (4.8, -14.9, .9), 17: (4.1, -13.4, -4.4), 23: (3.4, -13, -7.8), 28: (3.2, -13.1, -11), 34: (3.4, -14.3, -18)},
 20: {4: (0, -15.6, 6.6), 7: (0, -16.9, 2.8), 9: (0, -16.7, .9), 17: (0, -14.9, -4.4), 23: (0, -13.6, -7.8), 28: (0, -13.4, -11), 34: (0, -15.0, -18)},
}

def sdf_skin(P):
    return HS.head_sdf(P, eyes=False)

def front_y(xz, hi=5.5, lo=-6.0):
    """first hit of a ray travelling backwards from the front"""
    xz = np.asarray(xz, float); n = len(xz); ys = np.linspace(hi, lo, 231)
    P = np.stack([np.repeat(xz[:, 0], 231), np.tile(ys, n), np.repeat(xz[:, 1], 231)], 1)
    d = peval(sdf_skin, P).reshape(n, 231)
    out = np.empty(n)
    for i in range(n):
        k = np.argmax(d[i] < 0) if (d[i] < 0).any() else 230
        k = max(k, 1); a, b = d[i, k - 1], d[i, k]
        out[i] = ys[k - 1] + (ys[k] - ys[k - 1]) * (a / (a - b) if a != b else 0)
    return out

def grid_positions():
    cols = {c: {r: list(p) for r, p in rows.items()} for c, rows in COLS.items()}
    q = [(c, r) for c in cols for r in cols[c] if cols[c][r][1] is None]
    ys = front_y([(cols[c][r][0], cols[c][r][2]) for c, r in q])
    for (c, r), y in zip(q, ys): cols[c][r][1] = y
    G = np.full((NR + 1, NC + 1, 3), np.nan)
    full = [c for c in cols if c not in (1, 3)]
    key = {}
    for c in full:
        rr = sorted(cols[c]); key[c] = Curve1D(rr, np.array([cols[c][r] for r in rr]))
    part = {c: Curve1D(sorted(cols[c]), np.array([cols[c][r] for r in sorted(cols[c])])) for c in (1, 3)}
    for r in range(4, NR + 1):
        ks = list(full)
        if 13 <= r <= 17: ks.append(1)
        if 11 <= r <= 17: ks.append(3)
        ks = sorted(ks); P = np.array([(part[c] if c in (1, 3) else key[c])(r) for c in ks])
        G[r] = Curve1D(ks, P)(np.arange(NC + 1))
    pole = np.array([0, -7.2, 11.8])
    u0 = (pole - HS.C0) / np.linalg.norm(pole - HS.C0)
    for c in range(NC + 1):
        u1 = G[4, c] - HS.C0; u1 /= np.linalg.norm(u1); w = np.arccos(np.clip(u0 @ u1, -1, 1))
        for r in range(4):
            t = (r + 0.0) / 4
            u = (np.sin((1 - t) * w) * u0 + np.sin(t * w) * u1) / np.sin(w)
            G[r, c] = HS.C0 + u * HS.BASE.radius(u[None])[0]
    G[:, 0, 0] = 0; G[:, NC, 0] = 0
    return G

# ------------------------------------------------------------------------- eyelids
def lid_rim(k):
    """rim point k (float 0..20): 0 medial canthus -> 10 lateral canthus over the upper lid -> 20 along lower lid"""
    pass

def _rim_table():
    out = []
    for pts, curve in ((HS.UP_PTS, HS.B_UP), (HS.LO_PTS, HS.B_LO)):
        ang = HS._ang(pts); rad = []
        for x, y, z in pts: rad.append(np.sqrt(x * x + y * y + z * z) if y != 0 else HS.EYE_R + 0.012)
        rc = Curve1D(ang[:, 0], np.array(rad))
        a = np.linspace(ang[0, 0], ang[-1, 0], 401); b = curve(a)
        s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(a), np.diff(b)))])
        aa = np.interp(np.linspace(0, s[-1], 11), s, a)
        out.append(np.stack([aa, curve(aa), rc(aa)], 1))
    return np.vstack([out[0], out[1][1:-1][::-1]])           # 20 rows: a,b,r

RIM = _rim_table()

def lid_pt(a, b, r):
    return HS.EYE_C + r[..., None] * np.stack([np.sin(a) * np.cos(b), np.cos(a) * np.cos(b), np.sin(b)], -1)

def eye_rings(outer):
    """outer: (20,3) block boundary points (ordered like RIM). returns rings list outer->inner"""
    k = np.arange(20); a, b, r = RIM.T
    nxt, prv = np.roll(np.arange(20), -1), np.roll(np.arange(20), 1)
    t = np.stack([a[nxt] - a[prv], b[nxt] - b[prv]], 1); t /= np.linalg.norm(t, axis=1, keepdims=True)
    n = np.stack([-t[:, 1], t[:, 0]], 1)
    n[0] = (-1, 0.0); n[10] = (1, 0.10)
    up = np.zeros(20); up[1:10] = np.sin(np.pi * np.arange(1, 10) / 10) ** 0.55
    lo = np.zeros(20); lo[11:20] = np.sin(np.pi * np.arange(1, 10) / 10) ** 0.55
    ca = 1 - up - lo
    def ring(ou, ol, oc, ru, rl, rc):
        off = (ou * up + ol * lo + oc * ca) / HS.EYE_R; dr = ru * up + rl * lo + rc * ca
        return lid_pt(a + n[:, 0] * off, b + n[:, 1] * off, r + dr)
    E6 = ring(0, 0, 0, 0, 0, 0.0)
    E5 = ring(.050, .045, .03, .135, .115, .06)
    E4 = ring(.20, .17, .10, .165, .150, .10)
    E3 = ring(.36, .38, .20, .115, .155, .13)
    E2 = ring(.47, .66, .33, .245, .20, .17)
    E7 = ring(-.02, -.02, -.02, 0.0, 0.0, 0.0)
    E8 = ring(.42, .40, .05, .010, .010, -.03)
    # E2 blended toward skin sdf, E1 midway to the boundary
    w = (0.35 * up + 0.8 * lo + 0.6 * ca)[:, None]
    E2 = E2 * (1 - w) + project(sdf_skin, E2, 5) * w
    E1 = project(sdf_skin, 0.52 * E2 + 0.48 * outer, 5)
    return [E1, E2, E3, E4, E5, E6, E8]

# ------------------------------------------------------------------------- mouth
MK = np.array([0, .13, .27, .42, .57, .71, .84, .94, 1.0])        # x distribution centre -> corner

def lip_lines():
    """named curves (x,z) as functions of s=x/xc for upper and lower lip"""
    xc, zc = 2.36, -7.05
    s = np.array([0, .12, .25, .45, .65, .85, 1.0])
    d = {
     'u_out':  Curve1D(s, np.array([-5.92, -5.86, -5.9, -6.1, -6.38, -6.68, -6.95])),
     'u_bord': Curve1D(s, np.array([-6.34, -6.25, -6.24, -6.42, -6.64, -6.86, -7.035])),
     'u_mid':  Curve1D(s, np.array([-6.7, -6.67, -6.65, -6.72, -6.82, -6.95, -7.045])),
     'part':   Curve1D(s, np.array([-7.03, -7.02, -7.00, -7.01, -7.03, -7.05, -7.05])),
     'l_mid':  Curve1D(s, np.array([-7.45, -7.45, -7.42, -7.36, -7.27, -7.16, -7.06])),
     'l_bord': Curve1D(s, np.array([-7.9, -7.89, -7.85, -7.72, -7.51, -7.26, -7.065])),
     'l_out':  Curve1D(s, np.array([-8.42, -8.4, -8.34, -8.16, -7.88, -7.5, -7.15])),
    }
    return xc, zc, d

def mouth_rings(outer):
    """outer (17,3): upper centre -> corner (8) -> lower centre. returns rings outer->inner"""
    xc, zc, L = lip_lines()
    s = MK; x = s * xc
    def on(zu, zl, xu, xl, push=0.0):
        P = np.concatenate([np.stack([xu, zu], 1), np.stack([xl, zl], 1)[:-1][::-1]])
        y = front_y(P); return np.stack([P[:, 0], y + push, P[:, 1]], 1)
    out_x = s * xc + 0.42 * smoothstep(.55, 1.0, s)
    M2 = on(L['u_out'](s), L['l_out'](s), out_x, out_x)
    bx = s * xc + 0.10 * smoothstep(.7, 1.0, s)
    M3 = on(L['u_bord'](s), L['l_bord'](s), bx, bx)
    M4 = on(L['u_mid'](s), L['l_mid'](s), x, x)
    yp = Curve1D([0, .25, .5, .75, 1.0], [1.93, 1.87, 1.58, 1.12, 0.60])(s)
    pz = L['part'](s)
    fall = 1 - s ** 3
    M5u = np.stack([x * .995, yp + .22 * fall, pz + .13 * fall], 1); M5l = np.stack([x * .995, yp + .20 * fall, pz - .13 * fall], 1)
    M6 = np.stack([x * .985, yp, pz], 1)
    M7u = np.stack([x * .96, yp - .34, pz + .16 * fall], 1); M7l = np.stack([x * .96, yp - .34, pz - .16 * fall], 1)
    M8u = np.stack([x * 1.02, yp - .62, pz + 1.35 * fall + .1], 1); M8l = np.stack([x * 1.02, yp - .62, pz - 1.35 * fall - .1], 1)
    back = Curve1D([0, .5, 1.0], [-1.2, -1.7, -2.6])(s)
    M9u = np.stack([x * 1.03, back, pz + 1.65 * (1 - s ** 4) + .05], 1); M9l = np.stack([x * 1.03, back, pz - 1.95 * (1 - s ** 4) - .05], 1)
    M10u = np.stack([x * .8, back * 0 - 4.4, pz + .9 * (1 - s ** 2) + .02], 1); M10l = np.stack([x * .8, back * 0 - 4.4, pz - 1.3 * (1 - s ** 2) - .02], 1)
    J = lambda u, l: np.vstack([u, l[:-1][::-1]])
    M1 = project(sdf_skin, 0.55 * M2 + 0.45 * outer, 5)
    return [M1, M2, M3, M4, J(M5u, M5l), J(M6, M6), J(M7u, M7l), J(M8u, M8l), J(M9u, M9l), J(M10u, M10l)]

# ------------------------------------------------------------------------- ear
EAR_O = np.array([7.35, -7.6, -1.35])
def ear_frame():
    """columns: u (backwards), v (up), w (outwards)"""
    lean = np.radians(12); flare = np.radians(26)
    v = np.array([0.03, -np.sin(lean), np.cos(lean)])
    u = np.array([np.sin(flare), -np.cos(flare), -0.12]); u -= v * (u @ v); u /= np.linalg.norm(u)
    w = np.cross(v, u); w = w if w[0] > 0 else -w
    return np.stack([u, v / np.linalg.norm(v), w / np.linalg.norm(w)], 1)

#           angle(deg): 0=front, 90=top, 180=back, 270=bottom ; values (u,v,w)
EAR_LOOPS = {
 'back1': {0: (-.62, .2, -.10), 45: (-.45, 1.9, -.15), 90: (.75, 2.75, -.25), 135: (1.65, 2.2, -.45), 180: (1.75, .5, -.55), 225: (1.25, -1.2, -.45), 270: (.25, -2.35, -.1), 315: (-.5, -1.5, -.05)},
 'back2': {0: (-.60, .2, .02), 45: (-.48, 2.2, .10), 90: (.85, 3.20, .20), 135: (2.15, 2.70, .15), 180: (2.42, .6, .10), 225: (1.75, -1.3, .05), 270: (.35, -2.65, .10), 315: (-.50, -1.7, .05)},
 'helix': {0: (-.55, .25, .14), 45: (-.42, 2.35, .36), 90: (.90, 3.45, .56), 135: (2.40, 2.90, .60), 180: (2.70, .6, .58), 225: (1.95, -1.45, .42), 270: (.42, -2.88, .28), 315: (-.45, -1.85, .16)},
 'helixi': {0: (-.42, .30, .22), 45: (-.18, 2.10, .52), 90: (.90, 3.05, .72), 135: (2.08, 2.58, .78), 180: (2.35, .6, .74), 225: (1.65, -1.35, .52), 270: (.38, -2.45, .40), 315: (-.30, -1.70, .26)},
 'scapha': {0: (-.30, .35, .20), 45: (.02, 1.80, .30), 90: (.90, 2.65, .40), 135: (1.80, 2.25, .42), 180: (2.02, .6, .40), 225: (1.42, -1.15, .38), 270: (.38, -1.85, .42), 315: (-.18, -1.40, .34)},
 'anti': {0: (-.18, .35, .16), 45: (.18, 1.35, .28), 90: (.85, 1.85, .50), 135: (1.42, 1.55, .62), 180: (1.58, .45, .66), 225: (1.15, -.75, .60), 270: (.42, -1.15, .52), 315: (-.02, -.95, .42)},
 'concha': {0: (-.08, .20, .02), 45: (.18, .85, -.05), 90: (.65, 1.10, .02), 135: (1.05, .90, .08), 180: (1.15, .20, .10), 225: (.88, -.50, .10), 270: (.42, -.75, .12), 315: (.08, -.55, .10)},
 'canal': {0: (.0, .05, -.30), 45: (.15, .40, -.42), 90: (.45, .50, -.42), 135: (.70, .35, -.40), 180: (.75, .0, -.38), 225: (.60, -.30, -.35), 270: (.35, -.40, -.32), 315: (.10, -.25, -.30)},
}

def ear_loop(name, ang):
    d = EAR_LOOPS[name]; P = np.array([d[a] for a in sorted(d)], float)
    tab = catmull(P, 360, closed=True)
    # tragus bump on the front of the inner loops
    i = np.mod(ang, 360) / 360 * 360
    i0 = np.floor(i).astype(int) % 360; f = (i - np.floor(i))[:, None]
    Q = tab[i0] * (1 - f) + tab[(i0 + 1) % 360] * f
    g = np.exp(-0.5 * (((ang + 180) % 360 - 180) / 26) ** 2)
    if name in ('scapha', 'anti'): Q[:, 2] += .32 * g; Q[:, 0] += .16 * g
    if name in ('helixi',): Q[:, 2] += .10 * g
    F = ear_frame()
    return EAR_O + Q @ F.T

# ------------------------------------------------------------------------- assemble

def block_loop(G, blk):
    r0, r1, c0, c1 = blk
    return G, r0, r1, c0, c1

def build_half():
    P = grid_positions()
    C = Cage(); G = -np.ones((NR + 1, NC + 1), int)
    def inside(r, c, b): return b[0] < r < b[1] and b[2] < c < b[3]
    for r in range(1, NR + 1):
        for c in range(NC + 1):
            if inside(r, c, EYE) or inside(r, c, EAR) or inside(r, c, NOSTRIL): continue
            if MOUTH[0] < r < MOUTH[1] and c < MOUTH[3]: continue
            G[r, c] = C.add(P[r, c])
    pole = C.add(P[0, 0])
    ids = [i for i in G.ravel() if i >= 0]
    V = np.array(C.v)
    # project the raw grid
    W = project(sdf_skin, V, 8, maxstep=0.6)
    cen = np.abs(V[:, 0]) < 1e-6; W[cen, 0] = 0
    for i in range(len(V)): C.v[i] = W[i]
    # faces of the main grid
    def blocked(r, c):
        for b in (EYE, EAR, NOSTRIL, MOUTH):
            if b[0] <= r < b[1] and b[2] <= c < b[3]: return True
        return False
    for c in range(NC):
        C.region = 'scalp'; C.quad(pole, G[1, c], G[1, c + 1])
    for r in range(1, NR):
        for c in range(NC):
            if blocked(r, c): continue
            C.region = 'neck' if r >= 28 else ('scalp' if (r < 5 or c >= 13 and r < 20) else 'face')
            C.quad(G[r, c], G[r + 1, c], G[r + 1, c + 1], G[r, c + 1])
    V = lambda ids: np.array([C.v[i] for i in ids])
    # --- eye block boundary: start at medial mid, go over the top
    r0, r1, c0, c1 = EYE; rm = (r0 + r1) // 2
    loop = [G[r, c0] for r in range(rm, r0, -1)] + [G[r0, c] for c in range(c0, c1)] + [G[r, c1] for r in range(r0, r1)] + [G[r1, c] for c in range(c1, c0, -1)] + [G[r, c0] for r in range(r1, rm, -1)]
    assert len(loop) == 20
    C.region = 'eyelid'; rings = [loop]
    for k, R in enumerate(eye_rings(V(loop))):
        rings.append(C.addv(R))
    C.rings(rings, closed=True)
    for k, L in enumerate(rings): C.tag(f'eye{k}', L)
    # --- mouth
    r0, r1, _, c1 = MOUTH
    loop = [G[r0, c] for c in range(0, c1)] + [G[r, c1] for r in range(r0, r1)] + [G[r1, c] for c in range(c1, -1, -1)]
    assert len(loop) == 17
    C.region = 'lips'; rings = [loop]
    for R in mouth_rings(V(loop)):
        R[0, 0] = 0; R[-1, 0] = 0; rings.append(C.addv(R))
    C.region = 'face'; C.rings(rings[:3], closed=False)
    C.region = 'lips'; C.rings(rings[2:8], closed=False)
    C.region = 'mouthbag'; C.rings(rings[7:], closed=False)
    last = rings[-1]                                           # close the back of the mouth bag
    G2 = np.array([last[:9], last[8:][::-1]]); 
    for i in range(8):
        a, b, c_, d = last[i], last[i + 1], last[16 - i - 1], last[16 - i]
        if len({a, b, c_, d}) == 4: C.quad(a, d, c_, b)
        else: C.quad(*list(dict.fromkeys((a, d, c_, b))))
    for k, L in enumerate(rings): C.tag(f'lip{k}', L)
    # --- nostril
    r0, r1, c0, c1 = NOSTRIL
    loop = [G[r0, c0], G[r0, c0 + 1], G[r0, c1], G[r0 + 1, c1], G[r1, c1], G[r1, c0 + 1], G[r1, c0], G[r0 + 1, c0]]
    B = V(loop); cen_ = np.array([.68, 2.12, -4.60])
    C.region = 'nostril'
    n1 = cen_ + (B - B.mean(0)) * np.array([.56, .62, .35]); n1 = project(sdf_skin, n1, 4, maxstep=.25)
    n2 = cen_ + (B - B.mean(0)) * np.array([.42, .56, .20]) + np.array([.02, -.12, .34])
    n3 = cen_ + (B - B.mean(0)) * np.array([.30, .42, .10]) + np.array([.0, -.35, .80])
    rings = [loop, C.addv(n1), C.addv(n2), C.addv(n3)]
    C.rings(rings, closed=True)
    C.cap_grid(rings[-1])
    for k, L in enumerate(rings): C.tag(f'nostril{k}', L)
    # --- ear
    r0, r1, c0, c1 = EAR; rm = 13
    loop = [G[r, c0] for r in range(rm, r0, -1)] + [G[r0, c] for c in range(c0, c1)] + [G[r, c1] for r in range(r0, r1)] + [G[r1, c] for c in range(c1, c0, -1)] + [G[r, c0] for r in range(r1, rm, -1)]
    assert len(loop) == 22
    B = V(loop); F = ear_frame(); q = (B - EAR_O) @ F; cu, cv = q[:, 0].mean(), q[:, 1].mean()
    ang = np.degrees(np.arctan2(q[:, 1] - cv, -(q[:, 0] - cu))) % 360
    ang = np.unwrap(np.radians(ang)); ang = np.degrees(ang)
    even = np.linspace(ang[0], ang[0] + 360 * np.sign(ang[-1] - ang[0]), 23)[:-1]; ang = 0.35 * ang + 0.65 * even
    C.region = 'ear'; rings = [loop]
    for name in ('back1', 'back2', 'helix', 'helixi', 'scapha', 'anti', 'concha', 'canal'):
        rings.append(C.addv(ear_loop(name, ang)))
    C.rings(rings, closed=True)
    C.cap_fan(rings[-1], np.array([C.v[i] for i in rings[-1]]).mean(0) + F[:, 2] * -.15, flip=True)
    for k, L in enumerate(rings): C.tag(f'ear{k}', L)
    C.tag('neckring', G[NR]); C.tag('pole', [pole])
    C.grid_ids = G
    return C

def relax(C, it=12):
    """tangential smoothing of the open skin regions; landmark rings stay put"""
    V, faces = C.arrays(); n = len(V); ev, deg = lap_matrix(faces, n)
    free = np.zeros(n)
    face_ids = set()
    for q, t in zip(C.f, C.ftag):
        if t in ('scalp', 'face', 'neck', 'eyelid'): face_ids.update(q)
    free[list(face_ids)] = 1
    G = C.grid_ids
    for t in C.tags:
        if t.startswith(('eye', 'lip', 'nostril', 'ear')) and t not in ('eye0', 'eye1', 'lip0', 'lip1', 'ear0'):
            free[C.tags[t]] = 0
    keep = [i for r in range(7, 18) for i in G[r, :5] if i >= 0]
    free[keep] *= 0.15
    free[C.tags['neckring']] = 0; free[C.tags['pole']] = 0
    cen = np.abs(V[:, 0]) < 1e-6
    act = free > 0
    for _ in range(it):
        W = smooth(V, ev, deg, 0.5, 1, free); W[cen, 0] = 0
        W[act] = project(sdf_skin, W[act], 2, maxstep=0.4); W[cen, 0] = 0
        V = W
    C.v = [p for p in V]
    return C

def build(verbose=True):
    C = relax(build_half())
    M = mirror_x(C); M.half_grid = C.grid_ids
    if verbose: print('head cage: verts', len(M.v), 'faces', len(M.f))
    return M

def refine(M):
    """Catmull-Clark + re-projection of the free skin"""
    V, faces = M.arrays(); V2, F2, _, info = subdivide(V, faces)
    tags = subdivide_tags(M.tags, len(V), info, faces)
    n = info['n']; ftag2 = []
    for q, t in zip(faces, M.ftag): ftag2 += [t] * len(q)
    skin = np.zeros(len(V2), bool)
    for q, t in zip(F2, ftag2):
        if t in ('scalp', 'face', 'neck'): skin[list(q)] = True
    for k, ids in tags.items():
        if k[:-2] in ('lip3', 'lip4', 'lip5', 'lip6', 'lip7', 'lip8') or k.startswith(('nostril', 'ear')) and not k.startswith('ear0'): skin[ids] = False
    W = V2.copy(); W[skin] = project(sdf_skin, V2[skin], 3, maxstep=0.15, relax=0.8)
    cen = np.abs(V2[:, 0]) < 1e-9; W[cen, 0] = 0
    # closed mouth: upper and lower contact line coincide (tiny overlap) so no gap shows at rest
    em = {tuple(sorted((int(a), int(b)))): i for i, (a, b) in enumerate(info['edges'])}
    for sfx in ('_l', '_r'):
        for ring, ov in ((6, .035), (5, .0)):
            ids = M.tags[f'lip{ring}{sfx}']; L = []
            for i in range(16): L += [ids[i], n + em[tuple(sorted((int(ids[i]), int(ids[i + 1]))))]]
            L.append(ids[16]); u, l = np.array(L[:16]), np.array(L[::-1][:16])
            if ring == 6: m = .5 * (W[u] + W[l]); W[u] = m - [0, 0, ov]; W[l] = m + [0, 0, ov]
            else: d = np.minimum(W[u][:, 2] - W[l][:, 2] - .05, .16) * .5; W[u, 2] -= np.maximum(d, 0); W[l, 2] += np.maximum(d, 0)
    return W, F2, tags, ftag2, info

if __name__ == '__main__':
    import time; t = time.time(); M = build(); W, F2, tags, ft, info = refine(M)
    print('refined', len(W), len(F2), 'tris', 2 * len(F2), round(time.time() - t, 1), 's')
