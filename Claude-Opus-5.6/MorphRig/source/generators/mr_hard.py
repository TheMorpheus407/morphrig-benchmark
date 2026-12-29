"""MORPHRIG - hard-surface parts: cyber arm, emitter, power cell, blade, armour plates, belt gear, beacon.

Every builder returns Cage objects in sculpt space (cm).  Regions name the paint / bone zone.
Right-arm parts are built on the left-arm frame and mirrored.
"""
import numpy as np
from mr_sdf import *
import mr_skeleton as SK, mr_body_sculpt as BS
from mr_topo import Cage, orient
from mr_body import project_off, cast

class Fr:
    """local frame -> sculpt space"""
    def __init__(self, o, x, y, z): self.o = np.asarray(o, float); self.R = np.stack([SK.unit(x), SK.unit(y), SK.unit(z)], 1)
    def __call__(self, p): return self.o + np.asarray(p, float) @ self.R.T
    def at(self, p): return Fr(self(p), self.R[:, 0], self.R[:, 1], self.R[:, 2])
    def inv(self, P): return (np.asarray(P, float) - self.o) @ self.R

def cage(): C = Cage(); C.seams = set(); return C

# ------------------------------------------------------------------ primitives

def sect(n, a, b, e=2.0, rot=0.0):
    """super-ellipse outline (n points) in a plane"""
    t = np.arange(n) * 2 * np.pi / n + rot; c, s = np.cos(t), np.sin(t)
    return np.stack([a * np.sign(c) * np.abs(c) ** (2 / e), b * np.sign(s) * np.abs(s) ** (2 / e)], 1)

def loft(C, fr, stations, region, n=16, cap0=True, cap1=True, axis='x'):
    """stations: (t, a, b, exponent[, cy, cz]) along local x; section spans local y,z"""
    C.region = region; loops = []
    for st in stations:
        t, a, b, e = st[:4]; cy, cz = (st[4], st[5]) if len(st) > 4 else (0, 0)
        s = sect(n, a, b, e, np.pi / n if n in (8, 12) else 0)
        L = np.stack([np.full(n, t), s[:, 0] + cy, s[:, 1] + cz], 1); loops.append(C.addv(fr(L)))
    C.rings(loops, closed=True)
    for c, L, st in ((cap0, loops[0], stations[0]), (cap1, loops[-1], stations[-1])):
        if c: C.cap_grid(L)
    return loops

def bevel_cyl(C, fr, r, h, bev, region, n=16, axis=2, r1=None, cap0=True, cap1=True, inset=None):
    """capped cylinder along local `axis`, centred, half height h. inset=(radius, depth): recessed face on the + side"""
    r1 = r if r1 is None else r1
    prof = [(r - bev, -h), (r, -h + bev), (r1, h - bev), (r1 - bev, h)]
    if inset: prof += [(inset[0], h), (inset[0] - .12 * r, h - inset[1])]
    C.region = region; loops = []; t = np.arange(n) * 2 * np.pi / n + np.pi / n
    a, b = [(1, 2), (2, 0), (0, 1)][axis]
    for rr, z in prof:
        L = np.zeros((n, 3)); L[:, a] = rr * np.cos(t); L[:, b] = rr * np.sin(t); L[:, axis] = z; loops.append(C.addv(fr(L)))
    C.rings(loops, closed=True)
    if cap0: C.cap_grid(loops[0])
    if cap1: C.cap_grid(loops[-1])
    return loops

def rbox(C, fr, c, h, bev, region, taper=(1, 1), nseg=1, shear=(0, 0)):
    """chamfered box centre c, half extents h; +z face scaled by taper"""
    C.region = region; c = np.asarray(c, float); hx, hy, hz = h
    def rect(sx, sy, z, k):
        x, y = hx * sx, hy * sy; b = bev * k
        P = [(-x + b, -y), (x - b, -y), (x, -y + b), (x, y - b), (x - b, y), (-x + b, y), (-x, y - b), (-x, -y + b)]
        return np.array([(px, py, z) for px, py in P])
    L0 = rect(1 - bev / hx, 1 - bev / hy, -hz, .7); L1 = rect(1, 1, -hz + bev, 1); L2 = rect(*taper, hz - bev, 1); L3 = rect(taper[0] - bev / hx, taper[1] - bev / hy, hz, .7)
    loops = []
    for L in (L0, L1, L2, L3):
        f = ((L[:, 2] + hz) / (2 * hz))[:, None]; L = L + np.hstack([f * shear[0], f * shear[1], 0 * f]); loops.append(C.addv(fr(L + c)))
    C.rings(loops, closed=True)
    for L in (loops[0], loops[-1]):
        C.quad(L[0], L[1], L[2], L[7]); C.quad(L[7], L[2], L[3], L[6]); C.quad(L[6], L[3], L[4], L[5])
    return loops

def pipe(C, pts, r, region, n=8, caps=True, flat=None, up=(0, 0, 1)):
    """tube along polyline; flat=(w,t) gives a strap cross-section"""
    pts = np.asarray(pts, float); C.region = region; loops = []; m = len(pts)
    r = np.broadcast_to(r, (m,)); upv = np.asarray(up, float)
    for i in range(m):
        t = SK.unit(pts[min(i + 1, m - 1)] - pts[max(i - 1, 0)]); x = np.cross(t, upv)
        if np.linalg.norm(x) < 1e-3: x = np.cross(t, (1, 0, 0))
        x = SK.unit(x); y = np.cross(x, t); upv = y
        if flat is None: s = sect(n, r[i], r[i])
        else:
            w, h = flat; b = min(w, h) * .4; s = np.array([(w - b, -h), (w, -h + b), (w, h - b), (w - b, h), (-w + b, h), (-w, h - b), (-w, -h + b), (-w + b, -h)])
        loops.append(C.addv(pts[i] + s[:, :1] * x + s[:, 1:] * y))
    C.rings(loops, closed=True)
    if caps: C.cap_grid(loops[0]); C.cap_grid(loops[-1])
    return loops

def plate(C, P, fn, h, region, thick=.55, bev=.18, crown=0.0, under=.35, edge_drop=0.0):
    """conformal armour plate. P (nu,nv,3) grid of points (near the surface); projected to offset h above fn"""
    P = np.asarray(P, float); nu, nv = P.shape[:2]
    u = np.linspace(-1, 1, nu)[:, None]; v = np.linspace(-1, 1, nv)[None]
    cr = crown * (1 - np.maximum(np.abs(u), np.abs(v)) ** 2)
    Q = project_off(fn, P.reshape(-1, 3), (h + cr).ravel(), 8).reshape(nu, nv, 3)
    N = normals(fn, Q.reshape(-1, 3)).reshape(nu, nv, 3)
    # inset the top surface border for the bevel
    bi = [(0, j) for j in range(nv)] + [(i, nv - 1) for i in range(1, nu)] + [(nu - 1, j) for j in range(nv - 2, -1, -1)] + [(i, 0) for i in range(nu - 2, 0, -1)]
    cen = {}
    G = -np.ones((nu, nv), int); C.region = region
    inner = Q.copy()
    for (i, j) in bi:
        ii, jj = min(max(i, 1), nu - 2), min(max(j, 1), nv - 2); d = Q[ii, jj] - Q[i, j]; L = np.linalg.norm(d)
        inner[i, j] = Q[i, j] + d / max(L, 1e-6) * min(bev * 1.25, L * .45)
    for i in range(nu):
        for j in range(nv): G[i, j] = C.add(inner[i, j])
    C.grid(G)
    top = [G[i, j] for i, j in bi]
    e1 = C.addv([Q[i, j] - N[i, j] * bev for i, j in bi]); e2 = C.addv([Q[i, j] - N[i, j] * thick for i, j in bi])
    loops = [top, e1, e2]
    if under: loops.append(C.addv([Q[i, j] - N[i, j] * (thick + .1) + (inner[i, j] - Q[i, j]) * (under / bev) for i, j in bi]))
    C.rings(loops, closed=True)
    return G

def coons(top, right, bottom, left, nu, nv):
    """bilinear Coons patch; top/bottom run left->right (nv), left/right run top->bottom (nu)"""
    T, B = resample_arclen(catmull(top, 60), nv), resample_arclen(catmull(bottom, 60), nv)
    L, R = resample_arclen(catmull(left, 60), nu), resample_arclen(catmull(right, 60), nu)
    s = np.linspace(0, 1, nv)[None, :, None]; t = np.linspace(0, 1, nu)[:, None, None]
    return (1 - t) * T[None] + t * B[None] + (1 - s) * L[:, None] + s * R[:, None] - ((1 - s) * (1 - t) * T[0] + s * (1 - t) * T[-1] + (1 - s) * t * B[0] + s * t * B[-1])

def flipx(C):
    for i in range(len(C.v)): C.v[i] = np.asarray(C.v[i]) * [-1, 1, 1]
    return C

# ------------------------------------------------------------------ frames
FF = Fr(SK.ELBOW, SK.FARM_DIR, SK.unit(SK.HAND_Y - SK.FARM_DIR * (SK.HAND_Y @ SK.FARM_DIR)), np.cross(SK.FARM_DIR, SK.unit(SK.HAND_Y - SK.FARM_DIR * (SK.HAND_Y @ SK.FARM_DIR))))
if FF.R[2, 2] < 0: FF.R[:, 2] *= -1
_uy = SK.unit(np.array([0, 1.0, 0]) - SK.UARM_DIR * SK.UARM_DIR[1]); _uz = np.cross(SK.UARM_DIR, _uy); _uz = _uz if _uz[2] > 0 else -_uz
FU = Fr(SK.SHOULDER, SK.UARM_DIR, _uy, _uz)
FH = Fr(SK.WRIST, SK.HAND_X, SK.HAND_Y, SK.HAND_Z)

# ------------------------------------------------------------------ cyber arm (right)
def cyber_upper():
    C = cage(); n = 20
    loft(C, FU, [(17.6, 3.3, 3.3, 2.2), (18.4, 4.55, 4.55, 2.3), (20.0, 4.75, 4.70, 2.4), (21.3, 4.55, 4.45, 2.5), (21.5, 4.1, 4.0, 2.5)], 'cy_socket', n)
    loft(C, FU, [(21.2, 3.35, 3.2, 2.4), (22.0, 3.45, 3.3, 2.4), (22.3, 3.0, 2.9, 2.4), (22.9, 3.0, 2.9, 2.4), (23.2, 3.45, 3.3, 2.4), (24.0, 3.45, 3.3, 2.4), (24.3, 3.0, 2.9, 2.6), (25.6, 2.8, 2.7, 2.8)], 'cy_core', 16)
    # fork cheeks reaching around the hinge
    for s in (1, -1):
        fr = FU.at((26.0, 0, s * 3.05)); rbox(C, fr, (-1.3, 0, 0), (2.9, 2.25, .42), .16, 'cy_fork')
        bevel_cyl(C, FU.at((28.0, 0, s * 3.15)), 2.55, .62, .16, 'cy_fork', 16, axis=2)
        bevel_cyl(C, FU.at((28.0, 0, s * 3.80)), 1.55, .20, .08, 'cy_hub', 14, axis=2)
    return C

def cyber_fore():
    C = cage()
    # hinge drum + inner core
    bevel_cyl(C, FF.at((0, 0, 0)), 2.75, 2.40, .22, 'cy_drum', 18, axis=2)
    loft(C, FF, [(1.4, 2.2, 2.2, 2.4), (3.2, 3.0, 2.8, 2.4), (8.0, 3.55, 3.3, 2.4), (15.0, 3.2, 2.95, 2.4), (20.6, 2.75, 2.55, 2.4)], 'cy_core', 14)
    # shells: angular patches around the core.  angle 0 = +y (front/thumb), 90 = +z (dorsal)
    st = np.array([2.7, 4.2, 6.6, 9.4, 12.4, 15.4, 18.0, 20.0]); ry = np.array([3.35, 4.05, 4.45, 4.45, 4.15, 3.75, 3.45, 3.25]); rz = np.array([3.05, 3.75, 4.10, 4.05, 3.80, 3.45, 3.15, 2.95])
    def shell(a0, a1, region, t0=0, t1=8, dr=0.0, n=9, th=.45, cut0=(0, 0), cut1=(0, 0), stn=7):
        tt = np.linspace(0, 1, stn); aa = np.linspace(0, 1, n); G = np.zeros((stn, n, 3))
        for i, t in enumerate(tt):
            for j, a in enumerate(aa):
                edge = abs(2 * a - 1) ** 3; ta = np.interp(t0, range(8), st) + cut0[0] + cut0[1] * edge; tb = np.interp(t1 - 1, range(8), st) - cut1[0] - cut1[1] * edge
                x = ta + (tb - ta) * t; ang = np.radians(a0 + (a1 - a0) * a); y, z = np.cos(ang), np.sin(ang); e = 2.35
                k = (abs(y / (np.interp(x, st, ry) + dr)) ** e + abs(z / (np.interp(x, st, rz) + dr)) ** e) ** (-1 / e)
                G[i, j] = (x, y * k, z * k)
        core = lambda P: np.hypot(P[:, 1], P[:, 2]) * -1
        # build shell with bevel in local space
        W = G; ctr = np.stack([W[..., 0], 0 * W[..., 0], 0 * W[..., 0]], -1); N = W - ctr; N /= np.linalg.norm(N, axis=2, keepdims=True)
        nu, nv = stn, n; C.region = region
        bi = [(0, j) for j in range(nv)] + [(i, nv - 1) for i in range(1, nu)] + [(nu - 1, j) for j in range(nv - 2, -1, -1)] + [(i, 0) for i in range(nu - 2, 0, -1)]
        inner = W.copy(); bev = .14
        for i, j in bi:
            d = W[min(max(i, 1), nu - 2), min(max(j, 1), nv - 2)] - W[i, j]; L = np.linalg.norm(d); inner[i, j] = W[i, j] + d / L * min(bev * 1.3, L * .4)
        Gi = np.array([[C.add(FF(inner[i, j])) for j in range(nv)] for i in range(nu)]); C.grid(Gi)
        top = [Gi[i, j] for i, j in bi]; e1 = C.addv([FF(W[i, j] - N[i, j] * bev) for i, j in bi]); e2 = C.addv([FF(W[i, j] - N[i, j] * th) for i, j in bi]); e3 = C.addv([FF(inner[i, j] - N[i, j] * (th + .25)) for i, j in bi])
        C.rings([top, e1, e2, e3], closed=True)
    shell(-28, 200, 'cy_shell_a', 0, 8, 0.0, 13, cut0=(0, 1.3), cut1=(.2, .8), stn=8)       # dorsal shell (light)
    shell(206, 326, 'cy_shell_b', 1, 8, -.12, 8, cut0=(0, .6), cut1=(.4, .4), stn=6)         # palmar shell (dark)
    # pistons beside the hinge
    for s in (1, -1):
        p = [FF((1.6, 2.0, s * 1.7)), FF((4.4, 2.5, s * 2.2))]; pipe(C, p, .42, 'cy_piston', 8)
    return C

def cyber_wrist():
    C = cage()
    loft(C, FF, [(20.4, 2.7, 2.5, 2.3), (20.8, 3.25, 2.95, 2.3), (21.6, 3.30, 3.0, 2.3), (21.8, 3.0, 2.72, 2.3), (22.2, 3.0, 2.72, 2.3), (22.4, 3.25, 2.95, 2.3), (23.6, 3.1, 2.75, 2.3), (23.9, 2.65, 2.3, 2.3), (25.2, 2.4, 1.95, 2.2)], 'cy_wrist', 16)
    return C

HS = SK.HAND_S
def cyber_hand():
    C = cage(); H = Fr(SK.WRIST, SK.HAND_X * 1, SK.HAND_Y, SK.HAND_Z); k = HS
    bevel_cyl(C, H.at((.2, 0, 0)), 1.75, 2.35, .2, 'cy_drum', 14, axis=1)
    # palm chassis: loft along the hand with flattened sections
    loft(C, H, [(.6 * k, 2.2 * k, 1.05 * k, 3.2), (1.6 * k, 2.95 * k, 1.25 * k, 3.4), (4.2 * k, 3.45 * k, 1.30 * k, 3.6, -.10 * k, 0), (6.8 * k, 3.70 * k, 1.18 * k, 3.8, -.25 * k, .02 * k), (8.2 * k, 3.72 * k, 1.05 * k, 3.8, -.30 * k, .05 * k), (8.7 * k, 3.45 * k, .80 * k, 3.6, -.30 * k, .05 * k)], 'cy_palm', 16)
    # dorsal plate
    nu, nv = 6, 6; G = np.zeros((nu, nv, 3))
    for i in range(nu):
        x = (1.5 + 6.3 * i / (nu - 1)) * k; w = np.interp(i, [0, 2, 5], [2.0, 2.75, 3.15]) * k; cy = np.interp(i, [0, 5], [0, -.28]) * k
        for j in range(nv):
            u = 2 * j / (nv - 1) - 1; G[i, j] = H((x + (0 if i else .5 * abs(u)) - (.6 * abs(u) ** 2 if i == nu - 1 else 0), cy + u * w, (1.45 + .22 * (1 - u * u)) * k))
    def palm_top(P): return (H.inv(P)[:, 2] - 1.1 * k)
    plate(C, G, lambda P: (H.inv(P)[:, 2] - (1.02 * k + .30 * k * (1 - np.clip((H.inv(P)[:, 1] + .15) / (3.2 * k), -1, 1) ** 2))), .38, 'cy_dorsal', thick=.45, bev=.13, under=0)
    # knuckle bar
    for n in ('index', 'middle', 'ring', 'pinky'):
        p = SK.finger_points(n)[0]; r = SK.FINGERS[n]['r'][0] * k
        ax = SK.unit(SK.finger_points(n)[1] - p); sd = SK.unit(np.cross(SK.HAND_Z, ax)); f = Fr(p, ax, sd, np.cross(ax, sd))
        bevel_cyl(C, f, r * .98, r * .92, .12, 'cy_knuckle', 10, axis=1)
    p = SK.finger_points('thumb')[0]; ax = SK.unit(SK.finger_points('thumb')[1] - p); sd = SK.unit(np.cross(SK.HAND_Z, ax)); f = Fr(p, ax, sd, np.cross(ax, sd))
    bevel_cyl(C, f, 1.45 * k, 1.2 * k, .15, 'cy_knuckle', 12, axis=1)
    return C

def cyber_finger(name):
    """list of three rigid segments"""
    pts = SK.finger_points(name); r = np.array(SK.THUMB['r'] if name == 'thumb' else SK.FINGERS[name]['r']) * HS * (.96 if name != 'thumb' else .92); out = []
    for i in range(3):
        C = cage(); a, b = pts[i], pts[i + 1]; ax = SK.unit(b - a); hz = SK.HAND_Z if name != 'thumb' else SK.unit(SK.HAND_Z * .62 + SK.HAND_Y * .30 - SK.HAND_X * .45)
        z = SK.unit(hz - ax * (hz @ ax)); y = np.cross(z, ax); f = Fr(a, ax, y, z); L = np.linalg.norm(b - a); r0, r1 = r[i], r[i + 1]
        if i < 2:
            loft(C, f, [(r0 * .55, r0 * .62, r0 * .66, 2.6), (r0 * .95, r0 * .86, r0 * .92, 2.9), (L * .55, r1 * .92, r1 * .98, 2.9), (L - r1 * .92, r1 * .88, r1 * .92, 2.9), (L - r1 * .55, r1 * .60, r1 * .64, 2.6)], 'cy_phalanx', 10)
            bevel_cyl(C, f.at((L, 0, 0)), r1 * .90, r1 * .86, .09, 'cy_knuckle', 10, axis=1)
        else:
            loft(C, f, [(r0 * .55, r0 * .62, r0 * .66, 2.6), (r0 * .95, r0 * .88, r0 * .92, 2.8), (L * .60, r0 * .92, r0 * .92, 2.6), (L - r1 * .75, r1 * .98, r1 * .95, 2.4), (L - r1 * .22, r1 * .72, r1 * .66, 2.2, 0, -.04), (L, r1 * .30, r1 * .26, 2.0, 0, -.06)], 'cy_tip', 10)
        out.append(C)
    return out

# ------------------------------------------------------------------ emitter, cell, blade
EMIT_T = SK.FARM_LEN * .60
FE = FF.at((EMIT_T, 0, 4.2))                                  # emitter bone frame (x = shooting direction, z = away from the arm)
def emitter():
    C = cage(); f = FE
    rbox(C, f, (.2, 0, .05), (5.0, 2.05, .85), .28, 'em_body', taper=(.94, .84))
    rbox(C, f, (3.0, 0, 1.15), (2.5, 1.55, .75), .24, 'em_body', taper=(.86, .80), shear=(.2, 0))
    # barrel
    b = f.at((5.0, 0, 1.0))
    loft(C, b, [(-.8, 1.28, 1.28, 2), (.2, 1.28, 1.28, 2), (.45, 1.05, 1.05, 2), (2.6, 1.05, 1.05, 2), (2.8, 1.36, 1.36, 2), (4.0, 1.36, 1.36, 2), (4.15, 1.22, 1.22, 2)], 'em_barrel', 16, cap0=False, cap1=False)
    C.region = 'em_barrel'
    # hollow muzzle with glowing core
    t = np.arange(16) * 2 * np.pi / 16
    loops = []
    for x, r in ((4.15, 1.22), (4.12, .95), (3.0, .82)): loops.append(C.addv(b(np.stack([np.full(16, x), r * np.cos(t), r * np.sin(t)], 1))))
    C.rings(loops, closed=True); C.region = 'em_glow'; C.cap_grid(loops[-1])
    # cell cradle: two rails + rear stop, cell axis = local x, centre at (-2.6,0,1.75)
    for s in (1, -1): rbox(C, f, (-2.4, s * 1.62, 1.15), (2.7, .28, .75), .12, 'em_rail', taper=(1, .8))
    rbox(C, f, (.45, 0, 1.45), (.42, 1.45, 1.0), .16, 'em_body')
    # straps around the forearm (rigid clamps)
    for x in (-3.6, 3.2):
        a = np.radians(np.linspace(-38, 218, 15)); xx = x + EMIT_T
        rr = np.interp(xx, [10, 15, 18, 20], [4.75, 4.15, 3.75, 3.5]); P = np.stack([np.full(15, xx), rr * np.cos(a) * 1.0, rr * np.sin(a) * .93], 1)
        pipe(C, FF(P), 1, 'em_strap', flat=(.75, .16), up=FF.R[:, 0])
    return C

CELL_C = (-2.55, 0, 1.85)
def cell():
    C = cage(); f = FE.at(CELL_C)
    loft(C, f, [(-2.75, .85, .85, 2), (-2.6, 1.12, 1.12, 2), (-1.9, 1.18, 1.18, 2), (-1.75, 1.02, 1.02, 2)], 'cell_cap', 12, cap1=False)
    loft(C, f, [(-1.75, 1.02, 1.02, 2), (1.55, 1.02, 1.02, 2)], 'cell_glow', 12, cap0=False, cap1=False)
    loft(C, f, [(1.55, 1.02, 1.02, 2), (1.7, 1.18, 1.18, 2), (2.3, 1.18, 1.18, 2), (2.45, 1.05, 1.05, 2), (2.5, .5, .5, 2), (2.75, .45, .45, 2)], 'cell_cap', 12, cap0=False)
    for k in range(3):
        a = np.radians(90 + 120 * k); rbox(C, Fr(f((0, 1.10 * np.cos(a), 1.10 * np.sin(a))), f.R[:, 0], f.R[:, 1] * -np.sin(a) + f.R[:, 2] * np.cos(a), f.R[:, 1] * np.cos(a) + f.R[:, 2] * np.sin(a)), (-.1, 0, 0), (1.72, .20, .10), .05, 'cell_cap')
    return C

BLADE_T0 = SK.FARM_LEN * .16
FB = FF.at((BLADE_T0, -4.9, .6))                               # blade bone frame: x along the arm, z dorsal
def blade_housing():
    C = cage(); f = FB
    rbox(C, f, (9.7, .05, 0), (10.4, .82, 2.0), .26, 'bl_house', taper=(.95, .8))
    rbox(C, f, (18.6, -.1, 0), (2.1, 1.02, 1.55), .22, 'bl_guide')
    for x in (3.2, 13.0): rbox(C, f, (x, 1.2, 0), (1.3, .95, 1.1), .16, 'bl_guide')
    return C

def _blade(L, w0, w1, tip, region, th):
    """flat double-bevel blade in the x/z plane of FB; edge towards -z.. profile rows across the width"""
    C = cage(); f = FB; xs = np.linspace(0, L, 9); rows = []
    for x in xs:
        t = x / L; w = w0 + (w1 - w0) * t
        zt = w; zb = -w
        if tip: k = smoothstep(.62, 1.0, t); zt = w - (2 * w - .12) * k ** 1.25
        prof = [(zt, 0.0), (zt - .28 * (zt - zb) * .5, th), (zb + .75, th * .9), (zb, 0.0), (zb + .75, -th * .9), (zt - .28 * (zt - zb) * .5, -th)]
        rows.append(C.addv(f(np.array([(x, y, z) for z, y in prof]))))
    C.region = region; C.rings(rows, closed=True)
    for L_ in (rows[0], rows[-1]): C.quad(L_[0], L_[1], L_[4], L_[5]); C.quad(L_[1], L_[2], L_[3], L_[4])
    return C
def blade_1(): return _blade(20.0, 1.55, 1.50, False, 'blade_a', .30)
def blade_2():
    C = _blade(20.4, 1.32, 1.22, True, 'blade_b', .17); return C

# ------------------------------------------------------------------ armour
def pauldron():
    """two overlapping lames over the right deltoid (built left, mirrored)"""
    C = cage(); fn = BS.body_sdf; Q = SK.SHOULDER
    def lame(t0, t1, a0, a1, h, region, nu=7, nv=10, flare=0.0):
        G = np.zeros((nu, nv, 3))
        for i in range(nu):
            for j in range(nv):
                t = i / (nu - 1); a = np.radians(a0 + (a1 - a0) * j / (nv - 1)); e = abs(2 * j / (nv - 1) - 1)
                x = t0 + (t1 - t0) * t - .9 * e ** 2 * t; r = 6.2
                G[i, j] = FU((x, r * np.cos(a), r * np.sin(a)))
        plate(C, G, fn, h, region, thick=.55, bev=.17, crown=.25, under=.5)
    lame(3.4, 11.6, 8, 172, 1.35, 'pauldron_b')
    lame(-3.2, 6.2, -2, 182, 2.10, 'pauldron_a')
    return C

def chest_plate():
    C = cage(); fn = BS.torso_sdf
    f = lambda x, z: (x, 13.0, z)
    P = coons([f(2.6, 139.5), f(7.0, 141.6), f(11.6, 141.8)], [f(11.6, 141.8), f(13.4, 136.5), f(12.6, 129.4)], [f(5.2, 125.6), f(9.2, 126.6), f(12.6, 129.4)], [f(2.6, 139.5), f(2.5, 133.0), f(5.2, 125.6)], 8, 9)
    plate(C, P, fn, 2.15, 'chest_plate', thick=.8, bev=.2, crown=.35, under=.5)
    P2 = coons([f(-9.8, 131.6), f(-5.5, 130.4), f(-1.6, 131.6)], [f(-1.6, 131.6), f(-1.9, 127.6), f(-3.4, 123.6)], [f(-10.2, 124.8), f(-7.0, 123.6), f(-3.4, 123.6)], [f(-9.8, 131.6), f(-10.8, 128.2), f(-10.2, 124.8)], 5, 7)
    plate(C, P2, fn, 1.95, 'chest_plate_b', thick=.6, bev=.17, crown=.2, under=.4)
    return C

def back_unit():
    C = cage(); fr = Fr((0, -13.4, 133.0), (1, 0, 0), (0, 0, 1), (0, -1, 0)); fr = Fr((0, -13.2, 133.0), (1, 0, 0), SK.unit((0, .06, 1)), SK.unit((0, -1, .06)))
    rbox(C, fr, (0, 0, .9), (6.6, 9.2, 2.0), .75, 'back_body', taper=(.86, .90))
    rbox(C, fr, (0, 2.6, 3.0), (3.9, 4.6, .55), .25, 'back_panel', taper=(.92, .93))
    for s in (1, -1):
        bevel_cyl(C, fr.at((s * 4.9, -3.2, 2.5)), 1.25, 3.6, .3, 'back_tank', 12, axis=1)
    rbox(C, fr, (0, -5.6, 2.85), (2.6, 2.0, .45), .18, 'back_vent')
    return C

def belt():
    C = cage(); C.region = 'belt'; n = 40; loops = []; ang = np.arange(n) * 2 * np.pi / n
    fn = lambda P: BS.trouser_sdf(P, False)
    for z, o in ((104.1, -.2), (104.2, .55), (103.8, .95), (101.9, 1.0), (100.0, .95), (99.6, .55), (99.7, -.1)):
        D = np.stack([np.sin(ang), np.cos(ang), 0 * ang], 1); L = cast(fn, np.array([0, -1.0, min(z, 103.2)]), D, 26, o, 200); L[:, 2] = z - .35 * np.cos(ang) ** 2 * (np.cos(ang) > 0); loops.append(C.addv(L))
    C.rings(loops, closed=True)
    y = np.array([C.v[i] for i in loops[3]])[:, 1].max()
    fr = Fr((0, y - .1, 101.6), (1, 0, 0), (0, 0, 1), (0, 1, 0)); rbox(C, fr, (0, 0, .25), (3.0, 2.5, .65), .28, 'buckle', taper=(.9, .88)); rbox(C, fr, (0, 0, 1.0), (1.35, 1.35, .22), .12, 'buckle_c')
    return C

def _hip_frame(ang, z, off):
    th = np.radians(ang); D = np.array([[np.sin(th), np.cos(th), 0]]); p = cast(lambda P: BS.trouser_sdf(P, False), np.array([0, -1.0, z]), D, 26, off, 200)[0]
    n = normals(lambda P: BS.trouser_sdf(P, False), p[None], .3)[0]; n[2] *= .5; n = SK.unit(n); x = SK.unit(np.cross((0, 0, 1), n)); return Fr(p, x, np.cross(n, x), n)

def pouches():
    C = cage()
    f = _hip_frame(58, 96.2, 1.35); rbox(C, f, (0, 0, .2), (2.9, 3.7, 1.35), .4, 'pouch', taper=(.92, .92)); rbox(C, f, (0, 2.3, 1.25), (3.05, 1.7, .55), .22, 'pouch_flap')       # cell pouch (left front hip)
    f = _hip_frame(-62, 97.0, 1.2); rbox(C, f, (0, 0, .15), (2.5, 3.0, 1.15), .35, 'pouch', taper=(.92, .92)); rbox(C, f, (0, 1.8, 1.05), (2.65, 1.45, .5), .2, 'pouch_flap')
    f = _hip_frame(-88, 96.6, 1.2); rbox(C, f, (0, 0, .15), (1.9, 3.4, 1.0), .3, 'pouch', taper=(.92, .92)); rbox(C, f, (0, 2.2, .95), (2.0, 1.5, .45), .2, 'pouch_flap')
    return C
CELL_POUCH = _hip_frame(58, 96.2, 1.35)

def beacon_dock():
    C = cage(); f = BEACON_F
    rbox(C, f, (0, 0, -2.6), (3.6, 3.6, .7), .35, 'dock', taper=(.9, .9))
    for s in (1, -1): rbox(C, f, (s * 3.75, 0, -1.2), (.35, 1.5, 1.7), .14, 'dock')
    return C

BEACON_F = _hip_frame(151, 95.2, 4.35)                         # z axis points away from the body (beacon's own up axis)
def beacon():
    """puck shaped deployable beacon, local z = up when deployed; three folded legs"""
    C = cage(); f = BEACON_F; n = 18
    prof = [(3.1, -1.85), (3.55, -1.5), (3.75, -.55), (3.35, -.35), (3.35, .15), (3.75, .35), (3.45, 1.15), (2.55, 1.6)]
    t = np.arange(n) * 2 * np.pi / n; loops = [C.addv(f(np.stack([r * np.cos(t), r * np.sin(t), np.full(n, z)], 1))) for r, z in prof]
    for k in range(len(loops) - 1):
        C.region = 'bc_glow' if k == 3 else 'bc_body'; C.rings(loops[k:k + 2], closed=True)
    C.region = 'bc_body'; C.cap_grid(loops[0]); C.region = 'bc_top'
    bevel_cyl(C, f.at((0, 0, 1.75)), 2.55, .28, .12, 'bc_top', n, axis=2, inset=(1.5, .22)); bevel_cyl(C, f.at((0, 0, 2.15)), .95, .42, .2, 'bc_eye', 12, axis=2)
    for k in range(3):
        a = np.radians(30 + 120 * k); d = f.R[:, 0] * np.cos(a) + f.R[:, 1] * np.sin(a); s_ = np.cross(f.R[:, 2], d)
        rbox(C, Fr(f.o + d * 3.65 - f.R[:, 2] * .75, s_, f.R[:, 2], d), (0, 0, 0), (.62, 1.35, .38), .14, 'bc_leg')
    return C

def knee_guard():
    C = cage(); fn = BS.trouser_sdf; K = SK.KNEE
    def lame(z0, z1, a, h, reg, nu, nv, pinch=.0):
        G = np.zeros((nu, nv, 3))
        for i in range(nu):
            for j in range(nv):
                t = i / (nu - 1); u = 2 * j / (nv - 1) - 1; ang = np.radians(a * u * (1 - pinch * abs(2 * t - 1) ** 2)); z = z0 + (z1 - z0) * t - .8 * abs(u) ** 2 * (1 if z1 < z0 else 1)
                G[i, j] = (K[0] + 8 * np.sin(ang) + .2, K[1] + 8 * np.cos(ang), z)
        plate(C, G, fn, h, reg, thick=.7, bev=.18, crown=.45, under=.5)
    lame(57.6, 52.6, 46, .75, 'knee_b', 5, 8, .25); lame(54.2, 45.6, 52, 1.35, 'knee_a', 7, 9, .35)
    return C

def knee_strap():
    C = cage(); C.region = 'strap'; ang = np.arange(20) * 2 * np.pi / 20; loops = []
    for z, o in ((49.4, .05), (49.4, .32), (47.4, .32), (47.4, .05)):
        t = (SK.KNEE[2] - z) / (SK.KNEE[2] - SK.ANKLE[2]); c = SK.KNEE + (SK.ANKLE - SK.KNEE) * t
        loops.append(C.addv(cast(BS.trouser_sdf, np.array([c[0], c[1] - .3, z]), np.stack([np.sin(ang), np.cos(ang), 0 * ang], 1), 12, o, 140)))
    C.rings(loops, closed=True); return C

def shin_guard():
    C = cage(); fn = BS.boot_sdf; nu, nv = 8, 8; G = np.zeros((nu, nv, 3))
    for i in range(nu):
        t = i / (nu - 1); z = 33.4 - 18.2 * t; c = SK.KNEE + (SK.ANKLE - SK.KNEE) * ((SK.KNEE[2] - z) / (SK.KNEE[2] - SK.ANKLE[2]))
        for j in range(nv):
            u = 2 * j / (nv - 1) - 1; a = np.radians((66 - 18 * t) * u); G[i, j] = (c[0] + 7 * np.sin(a), c[1] + 7 * np.cos(a), z - (1.6 * u * u if i == 0 else 0) + (1.4 * u * u if i == nu - 1 else 0))
    plate(C, G, lambda P: np.minimum(fn(P), BS.LEG(P * np.array([1, 1, 1])) - .9), .75, 'shin', thick=.7, bev=.2, crown=.4, under=.4)
    return C

def boot_straps():
    C = cage(); C.region = 'strap'; ang = np.arange(20) * 2 * np.pi / 20
    for z0 in (17.6, 24.6):
        loops = []
        for z, o in ((z0 + 1.0, .05), (z0 + 1.0, .30), (z0 - 1.0, .30), (z0 - 1.0, .05)):
            c = SK.KNEE + (SK.ANKLE - SK.KNEE) * ((SK.KNEE[2] - z) / (SK.KNEE[2] - SK.ANKLE[2]))
            loops.append(C.addv(cast(BS.boot_sdf, np.array([c[0], c[1] - .4, z]), np.stack([np.sin(ang), np.cos(ang), 0 * ang], 1), 12, o, 140)))
        C.rings(loops, closed=True)
    return C

def thigh_rig():
    """strap + slim case on the right thigh (built left, mirrored)"""
    C = cage(); C.region = 'strap'; ang = np.arange(24) * 2 * np.pi / 24
    t = lambda z: SK.HIP + (SK.KNEE - SK.HIP) * ((SK.HIP[2] - z) / (SK.HIP[2] - SK.KNEE[2]))
    fn = lambda P: np.maximum(BS.trouser_sdf(P, False), .3 - P[:, 0])
    for z0 in (78.5, 71.0):
        loops = []
        for z, o in ((z0 + 1.1, .02), (z0 + 1.1, .34), (z0 - 1.1, .34), (z0 - 1.1, .02)):
            c = t(z); loops.append(C.addv(cast(fn, np.array([c[0], c[1], z]), np.stack([np.sin(ang), np.cos(ang), 0 * ang], 1), 14, o, 160)))
        C.rings(loops, closed=True)
    c = t(74.6); p = cast(fn, np.array([c[0], c[1], 74.6]), np.array([[1, .12, 0]]), 14, .75, 160)[0]
    f = Fr(p, (0, -1, 0), (0, 0, 1), (1, 0, -.03)); rbox(C, f, (0, 0, .25), (3.0, 5.6, .95), .4, 'case', taper=(.88, .93)); rbox(C, f, (0, 1.2, 1.25), (1.9, 3.0, .22), .1, 'case_p')
    return C

def strap():
    """hanging webbing strap (secondary motion), 3 bones"""
    P = catmull(SK.STRAP_CHAIN, 10); C = cage(); L = pipe(C, P, 1, 'strap_h', flat=(1.25, .16), up=(1, 0, 0)); 
    t = SK.unit(P[-1] - P[-2]); x = SK.unit(np.cross(t, (1, 0, 0))); f = Fr(P[-1] + t * .7, x, t, np.cross(x, t)); rbox(C, f, (0, 0, 0), (1.45, 1.15, .32), .14, 'strap_tip')
    C.loops = L; return C

def ear_comm():
    """small comm bead + stem on the left (shaved) side, and three temple studs"""
    from mr_skeleton import HEAD_ORIGIN as O
    C = cage(); p = O + np.array([8.35, -7.15, -1.5]); f = Fr(p, (0, 1, 0), (0, 0, 1), (1, -.25, 0)); bevel_cyl(C, f, 1.05, .42, .16, 'comm', 14, axis=2, inset=(.62, .12))
    pipe(C, [p + (.25, .5, -.3), p + (.15, 2.2, -1.5), p + (-.55, 4.4, -3.1)], [.26, .22, .17], 'comm', 6)
    return C

if __name__ == '__main__':
    tot = 0
    for n, fn in list(globals().items()):
        if n in ('cyber_upper', 'cyber_fore', 'cyber_wrist', 'cyber_hand', 'emitter', 'cell', 'blade_housing', 'blade_1', 'blade_2', 'pauldron', 'chest_plate', 'back_unit', 'belt', 'pouches', 'beacon_dock', 'beacon', 'knee_guard', 'knee_strap', 'shin_guard', 'boot_straps', 'thigh_rig', 'strap', 'ear_comm'):
            C = fn(); t = sum(len(q) - 2 for q in C.f); tot += t * (2 if n in ('knee_guard', 'knee_strap', 'shin_guard', 'boot_straps') else 1); print(f'{n:14s} tris {t}')
    t = sum(sum(len(q) - 2 for q in c.f) for n in ('thumb', 'index', 'middle', 'ring', 'pinky') for c in cyber_finger(n)); tot += t; print('fingers', t); print('TOTAL', tot)
