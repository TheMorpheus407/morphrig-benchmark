"""MORPHRIG - body / clothing cages (quads) fitted to the body sculpt.

parts:  torso (undersuit + vest + right sleeve, one shell), arm_l (skin arm + hand), trousers, boot (one side), sole (one side)
Everything in body sculpt space (cm, x left, y forward, z up).
"""
import numpy as np
from mr_sdf import *
import mr_skeleton as SK, mr_body_sculpt as BS
from mr_topo import Cage, orient, lap_matrix, smooth, subdivide, subdivide_tags, mirror_x, vnormals

def project_off(fn, P, off, it=6, h=0.03, maxstep=1.0):
    P = np.array(P, float); off = np.broadcast_to(off, (len(P),))
    for _ in range(it):
        g = grad(fn, P, h); d = peval(fn, P) - off
        g2 = np.maximum(np.einsum('ij,ij->i', g, g), 0.1)
        P -= np.clip(d / g2, -maxstep, maxstep)[:, None] * g
    return P

def cast(fn, O, D, tmax=30.0, off=0.0, n=160):
    """from inside point(s) O along D: distance where fn crosses `off` (first crossing)"""
    O = np.atleast_2d(O); D = np.atleast_2d(D); m = len(D); O = np.broadcast_to(O, D.shape)
    t = np.linspace(0.05, tmax, n)
    P = (O[:, None] + D[:, None] * t[None, :, None]).reshape(-1, 3)
    v = peval(fn, P).reshape(m, n) - off
    out = np.empty(m)
    for i in range(m):
        k = np.argmax(v[i] > 0) if (v[i] > 0).any() else n - 1
        k = max(k, 1); a, b = v[i, k - 1], v[i, k]
        out[i] = t[k - 1] + (t[k] - t[k - 1]) * (-a / (b - a) if b != a else 0)
    return O + D * out[:, None]

def seam_line(C, ids):
    C.seams.update(tuple(sorted((int(a), int(b)))) for a, b in zip(ids, ids[1:]))

def new_cage():
    C = Cage(); C.seams = set(); return C

NSEG = 18                      # around an arm

# ===================================================================== torso + sleeve
NCOL = 32
def torso_rows():
    """(z front, z side, z back, offset) for the horizontal rows below the arm holes"""
    return [(98.5, 98.5, 98.5, .10), (102.2, 102.2, 102.2, .15), (105.6, 105.8, 105.4, .18), (109.0, 109.8, 108.4, .18), (112.6, 114.0, 111.0, .15),
            (112.5, 113.9, 110.9, .60), (112.3, 113.7, 110.7, 1.25), (113.6, 115.0, 112.0, 1.40), (117.6, 118.6, 116.6, 1.30), (122.2, 122.8, 121.8, 1.30), (127.2, 127.6, 127.2, 1.35), (131.6, 132.6, 132.6, 1.40)]
R_HOLE0, R_HOLE1 = 11, 16
UPPER = {  # row -> {col: point}, offsets below
 16: ({0: (0, 9, 142.2), 4: (9.8, 6, 145.0), 6: None, 8: None, 10: None, 12: (9.6, -10, 146.6), 16: (0, -11.6, 145.4)}, 1.35),
 17: ({0: (0, 7, 144.8), 4: (7.6, 4.4, 148.3), 6: (11.0, 1.6, 150.4), 8: (12.2, -3.0, 152.2), 10: (11.0, -7.0, 151.0), 12: (7.2, -9.6, 150.0), 16: (0, -11.0, 149.6)}, 1.30),
}
COLLAR = [ # rows 18.. explicit points (no projection)
 {0: (0, 5.9, 146.8), 4: (5.9, 3.6, 149.9), 6: (7.6, .5, 152.0), 8: (8.1, -3.2, 153.2), 10: (7.2, -6.9, 153.4), 12: (4.9, -9.2, 153.2), 16: (0, -10.3, 153.0)},
 {0: (0, 6.8, 148.0), 4: (6.3, 4.4, 151.6), 6: (8.0, .8, 154.2), 8: (8.5, -3.2, 155.4), 10: (7.6, -7.2, 155.9), 12: (5.2, -9.7, 156.0), 16: (0, -10.8, 156.0)},
 {0: (0, 6.5, 148.6), 4: (6.0, 4.2, 152.2), 6: (7.7, .75, 154.8), 8: (8.15, -3.2, 156.0), 10: (7.3, -7.0, 156.5), 12: (5.0, -9.4, 156.6), 16: (0, -10.45, 156.6)},
 {0: (0, 6.0, 148.3), 4: (5.6, 3.9, 151.9), 6: (7.2, .6, 154.5), 8: (7.6, -3.2, 155.6), 10: (6.85, -6.7, 156.1), 12: (4.7, -9.0, 156.2), 16: (0, -9.95, 156.2)},
 {0: (0, 4.9, 147.2), 4: (4.9, 3.0, 148.6), 6: (5.9, .3, 150.4), 8: (6.2, -2.6, 151.4), 10: (5.6, -5.6, 152.0), 12: (3.9, -7.6, 152.4), 16: (0, -8.4, 152.6)},
 {0: (0, 4.95, 149.6), 4: (4.55, 2.6, 151.0), 6: (5.4, .3, 152.2), 8: (5.6, -2.3, 153.2), 10: (5.1, -5.0, 154.0), 12: (3.6, -6.7, 154.5), 16: (0, -7.35, 154.8)},
 {0: (0, 4.35, 149.7), 4: (4.1, 2.2, 151.1), 6: (4.95, .2, 152.3), 8: (5.15, -2.2, 153.3), 10: (4.7, -4.7, 154.1), 12: (3.3, -6.2, 154.6), 16: (0, -6.8, 154.9)},
 {0: (0, 4.1, 147.4), 4: (4.0, 2.0, 148.6), 6: (4.9, .1, 149.6), 8: (5.1, -2.4, 150.6), 10: (4.6, -5.0, 151.4), 12: (3.3, -6.6, 151.8), 16: (0, -7.2, 152.0)},
]

def _ring_from(d):
    """interpolate a half ring given at columns -> 32 points (mirrored)"""
    k = sorted(d); P = np.array([d[c] for c in k], float)
    ext_c = [-k[1]] + k + [32 - k[-2]]; ext_p = np.vstack([P[1] * [-1, 1, 1], P, P[-2] * [-1, 1, 1]])
    H = Curve1D(ext_c, ext_p)(np.arange(0, 17)); H[0, 0] = H[16, 0] = 0
    R = np.zeros((32, 3)); R[:17] = H; R[17:] = (H[1:16] * [-1, 1, 1])[::-1]
    return R

def armhole_frame():
    n = SK.unit([.90, .0, -.42]); f = np.array([0, 1.0, 0]); u = np.cross(n, f); u = u if u[2] > 0 else -u
    return np.array([16.4, -2.1, 142.6]), n, f, u

def armhole_loop(off, shift=0.0, n=NSEG, body=True):
    """n points: 0 = front, then up over the shoulder, back, armpit"""
    Q, nn, f, u = armhole_frame(); Q = Q + nn * shift
    ph = np.linspace(0, 2 * np.pi, n, endpoint=False)
    D = np.cos(ph)[:, None] * f + np.sin(ph)[:, None] * u
    P = cast(BS.arm_sdf, Q, D, 10.0, off)
    if body: P = project_off(BS.body_sdf, P, off, 8, maxstep=.8)
    return P

def arm_ring(t, n=NSEG, off=0.0, fn=BS.arm_sdf, tilt=0.0):
    """ring around the left arm; t in cm along the straightened chain"""
    ua, fa = SK.UARM_DIR, SK.FARM_DIR
    if t <= SK.UARM_LEN: c = SK.SHOULDER + ua * t
    else: c = SK.ELBOW + fa * (t - SK.UARM_LEN)
    w = smoothstep(SK.UARM_LEN - 4, SK.UARM_LEN + 4, t); ax = SK.unit(ua * (1 - w) + fa * w)
    Q, hn, _, _ = armhole_frame()
    w0 = tilt; ax = SK.unit(ax * (1 - w0) + hn * w0)
    f = SK.unit(np.array([0, 1.0, 0]) - ax * ax[1]); u = np.cross(ax, f); u = u if u[2] > 0 else -u
    ph = np.linspace(0, 2 * np.pi, n, endpoint=False)
    D = np.cos(ph)[:, None] * f + np.sin(ph)[:, None] * u
    return cast(fn, c, D, 11.0, off, 120)

def hole_ids(G, side):
    """ordered armhole boundary: front mid -> up -> back -> bottom (18 ids)"""
    c = (lambda k: k) if side > 0 else (lambda k: (32 - k) % 32)
    r0, r1 = R_HOLE0, R_HOLE1
    # front column 6, rows r0..r1 ; 5 cells high x 4 cells wide
    L = [G[r, c(6)] for r in range(r0 + 2, r1)] + [G[r1, c(k)] for k in range(6, 10)] + [G[r, c(10)] for r in range(r1, r0, -1)] + [G[r0, c(k)] for k in range(10, 6, -1)] + [G[r, c(6)] for r in range(r0, r0 + 2)]
    return L

def build_torso():
    C = new_cage(); rows = []; offs = []
    for zf, zs, zb, o in torso_rows():
        ang = np.arange(NCOL) * 360 / NCOL; th = np.radians(ang)
        cf = np.cos(th); z = np.where(cf > 0, zs + (zf - zs) * cf ** 2, zs + (zb - zs) * cf ** 2)
        rows.append(BS.TORSO.point(z, ang)); offs.append(np.full(NCOL, o))
    loop = armhole_loop(1.35)
    up = {r: dict(UPPER[r][0]) for r in UPPER}
    # hole corner points feed the row anchors
    idx = {}                                       # (row, col) -> loop index for the left hole
    ids = [(r, 6) for r in range(R_HOLE0 + 2, R_HOLE1)] + [(R_HOLE1, k) for k in range(6, 10)] + [(r, 10) for r in range(R_HOLE1, R_HOLE0, -1)] + [(R_HOLE0, k) for k in range(10, 6, -1)] + [(r, 6) for r in range(R_HOLE0, R_HOLE0 + 2)]
    for i, rc in enumerate(ids): idx[rc] = i
    for c in (6, 8, 10): up[16][c] = tuple(loop[idx[(16, c)]])
    top16 = _ring_from(up[16]); low = rows[R_HOLE0]
    for r in range(R_HOLE0 + 1, R_HOLE1):
        t = (r - R_HOLE0) / (R_HOLE1 - R_HOLE0); rows.append(low * (1 - t) + top16 * t); offs.append(np.full(NCOL, 1.38))
    rows.append(top16); offs.append(np.full(NCOL, UPPER[16][1])); rows.append(_ring_from(up[17])); offs.append(np.full(NCOL, UPPER[17][1]))
    nproj = len(rows)
    for d in COLLAR: rows.append(_ring_from(d)); offs.append(np.zeros(NCOL))
    P = np.array(rows); O = np.array(offs); NR = len(P)
    G = -np.ones((NR, NCOL), int)
    for r in range(NR):
        for c in range(NCOL):
            for s in (1, -1):
                k = c if s > 0 else (32 - c) % 32
                if R_HOLE0 < r < R_HOLE1 and 6 < k < 10: break
            else:
                G[r, c] = C.add(P[r, c])
    fixed = np.zeros(len(C.v), bool); off = np.zeros(len(C.v)); prj = np.zeros(len(C.v), bool)
    for r in range(NR):
        for c in range(NCOL):
            i = G[r, c]
            if i < 0: continue
            off[i] = O[r, c]; prj[i] = r < nproj; fixed[i] = r in (0, 4, 5, 6, 7) or r >= nproj
    for s in (1, -1):
        L = hole_ids(G, s)
        for i, v in enumerate(L):
            C.v[v] = loop[i] * [s, 1, 1]; fixed[v] = True; prj[v] = False
    # faces
    reg = lambda r: 'undersuit' if r < 4 else ('hem' if r < 7 else ('vest' if r < 17 else ('collar' if r < 21 else 'neckband')))
    for r in range(NR - 1):
        for c in range(NCOL):
            q = (G[r, c], G[r, (c + 1) % NCOL], G[r + 1, (c + 1) % NCOL], G[r + 1, c])
            k = c if c < 16 else 31 - c
            if min(q) < 0 or (R_HOLE0 <= r < R_HOLE1 and 6 <= k < 10): continue
            C.region = reg(r); C.quad(*q)
    # relax the free part of the shell
    V, F = C.arrays(); ev, deg = lap_matrix(F, len(V)); free = (~fixed).astype(float)
    bs = BS.body_sdf
    V[prj] = project_off(bs, V[prj], off[prj], 5)
    for _ in range(14):
        W = smooth(V, ev, deg, .5, 1, free); act = prj & ~fixed
        W[act] = project_off(bs, W[act], off[act], 2, maxstep=.6)
        V = .5 * (W + (W * [-1, 1, 1])[_mirror_ids(G, len(W))]) if True else W
    C.v = [p for p in V]
    # arm holes ------------------------------------------------------------------
    tg = {}
    for s, name in ((1, 'l'), (-1, 'r')):
        L = hole_ids(G, s); m = np.array([s, 1, 1]); flip = s < 0
        C.region = 'vest'
        r1 = C.addv(armhole_loop(1.20, .75) * m)
        r2 = C.addv(armhole_loop(.55 if s > 0 else .62, .80) * m)
        C.rings([L, r1, r2], closed=True, flip=not flip)
        if s > 0:
            r3 = C.addv(armhole_loop(.12, -.7, body=False) * m); r4 = C.addv(armhole_loop(-.1, -2.0, body=False) * m)
            C.region = 'vest'; C.rings([r2, r3, r4], closed=True, flip=not flip); C.tag('hole_l', [L, r1, r2, r3, r4])
        else:
            C.region = 'sleeve'; rr = [r2]
            for t, o, tl in ((4.2, .40, .62), (6.6, .40, .30), (9.2, .40, .10), (11.8, .40, 0), (14.4, .42, 0), (16.6, .45, 0)):
                rr.append(C.addv(arm_ring(t, off=o, tilt=tl) * m))
            C.rings(rr, closed=True, flip=not flip)
            C.region = 'cuff'
            q = [rr[-1]] + [C.addv(arm_ring(t, off=o) * m) for t, o in ((17.0, .95), (18.9, 1.0), (19.3, .55), (18.6, -.4))]
            C.rings(q, closed=True, flip=not flip); C.tag('sleeve_r', [rr[1:] + q[1:]]); C.sleeve_rings = rr + q[1:]
            seam_line(C, [x[13] for x in rr + q[1:]])
        C.tag('hole_' + name, [L, r1, r2])
    C.G = G; C.nproj = nproj; C.off = off
    # seams: back centre + under-arm sides + hem / collar separation
    seam_line(C, [G[r, 16] for r in range(0, 5)]); seam_line(C, [G[r, 8] for r in range(6, R_HOLE0 + 1)]); seam_line(C, [G[r, 24] for r in range(6, R_HOLE0 + 1)])
    seam_line(C, [G[r, 16] for r in range(17, NR)])
    for r in (5, 17, 21): seam_line(C, [G[r, c] for c in range(NCOL)] + [G[r, 0]])
    for c in (8, 24): seam_line(C, [G[r, c] for r in range(R_HOLE1, 18)])
    for name, s in (('l', 1), ('r', -1)):
        L = hole_ids(G, s); seam_line(C, L + [L[0]])
    return C

_mcache = {}
def _mirror_ids(G, n):
    k = id(G)
    if k not in _mcache:
        m = np.arange(n)
        for r in range(G.shape[0]):
            for c in range(NCOL):
                if G[r, c] >= 0: m[G[r, c]] = G[r, (32 - c) % 32]
        _mcache[k] = m
    return _mcache[k]

# ===================================================================== hand
HS = SK.HAND_S
def hand_local(P):
    q = (P - SK.WRIST) / HS
    return np.stack([q @ SK.HAND_X, q @ SK.HAND_Y, q @ SK.HAND_Z], 1)

def palm_sdf(P):
    L = hand_local(P)
    d = box(L, (4.9, -.25, .0), (4.4, 3.35, 1.05), 1.0)
    d = smin(d, ellipsoid(L, (0.0, 0, 0), (2.6, 2.62, 1.85)), 1.6)
    d = smin(d, ellipsoid(L, (3.3, 2.0, -.75), (3.3, 1.75, 1.35), rot_xyz(0, 0, 26)), 1.0)      # thenar
    d = smin(d, ellipsoid(L, (3.6, -2.45, -.55), (3.5, 1.35, 1.30)), .9)                         # hypothenar
    for n, f in SK.FINGERS.items():
        b = f['base']; d = smin(d, sphere(L, (b[0] - .1, b[1], b[2] - .02), .98 if n != 'pinky' else .84), .55)
        d -= .10 * seg_gauss(L, (2.0, b[1] * .35, 1.0), (b[0] - .6, b[1], b[2] + .95), .20)       # extensor tendons
    d += .22 * gauss(L, (5.6, -.2, -1.35), (2.2, 1.6, .7))                                        # palm hollow
    return d * HS

def finger_sdf(name):
    pts = SK.finger_points(name)
    if name == 'thumb': r = np.array(SK.THUMB['r']) * HS
    else: r = np.array(SK.FINGERS[name]['r']) * HS
    dors = SK.HAND_Z
    def fn(P):
        d = tube(P, pts[:-1], r[:-1], .25); a, b = pts[-2], pts[-1]
        ax = SK.unit(b - a); tip = b - ax * r[3]
        d = smin(d, capsule(P, a, tip, r[2], r[3] * 1.02), .2)
        for k in (1, 2): d = smin(d, sphere(P, pts[k], r[k] * 1.03), .18)
        # flexion creases / pads
        for k in (0, 1, 2):
            m = .5 * (pts[k] + pts[k + 1]); rr = r[k]
            d -= .06 * gauss(P, m - dors * rr * .8, (.75, .75, .75))
        nail = tip + dors * r[3] * .75 + ax * .15
        d += .05 * gauss(P, nail, (.55, .42, .35))
        return smin(d, palm_sdf(P), .75 if name != 'thumb' else 1.1)
    return fn

FN = ('index', 'middle', 'ring', 'pinky')

def finger_ring(pts, r, s, frame_up, n6, twist=0.0):
    pass

def build_arm_hand():
    C = new_cage(); C.region = 'arm'
    rings = []
    for sh, o in ((-2.4, -.35), (-.4, -.06)): rings.append(C.addv(armhole_loop(o, sh, body=False)))
    ts = [(3.6, .60), (6.2, .28), (8.8, .08), (11.4, 0), (14.0, 0), (16.6, 0), (19.2, 0), (21.6, 0), (23.6, 0), (25.3, 0), (26.7, 0), (28.0, 0), (29.3, 0), (30.7, 0), (32.6, 0), (35.0, 0), (37.8, 0), (40.8, 0), (43.8, 0), (46.6, 0), (49.0, 0), (50.9, 0), (52.2, 0)]
    for t, tl in ts: rings.append(C.addv(arm_ring(t, tilt=tl, fn=BS.arm_sdf)))
    C.rings(rings, closed=True, flip=True); C.tag('arm_rings', rings); C.arm_rings = rings; C.arm_t = [-2.4, -.6] + [t for t, _ in ts]
    # wrist ring index: 0 = thumb side(front), 4.5 = dorsal, 9 = pinky side, 13.5 = palmar  (18 points)
    # palm ring order: side(thumb) edge = points 17.5..0.5 -> use verts: top row 9 verts (8 cells), bottom row 9 verts
    # rotate by half a cell so that a vertical side edge faces the thumb: top verts = ring idx 0..8, bottom verts = idx 17..9
    H = lambda a, t, d: SK.hand_pt(a, t, d)
    top_x = np.linspace(1, 0, 9)
    P = []
    alongs = [1.5, 3.2, 5.0, 6.9, 8.6]
    fb = {n: np.array(SK.FINGERS[n]['base']) for n in FN}
    # column border positions (thumbward coordinate) at the knuckle line and at the web line
    cen = [fb[n][1] for n in FN]
    kb = [cen[0] + 1.02, cen[0], .5 * (cen[0] + cen[1]), cen[1], .5 * (cen[1] + cen[2]), cen[2], .5 * (cen[2] + cen[3]), cen[3], cen[3] - .92]
    ka = [fb['index'][0], fb['index'][0], 9.05, fb['middle'][0], 8.95, fb['ring'][0], 8.25, fb['pinky'][0], fb['pinky'][0]]
    web = [10.2, 10.4, 10.9, 11.0, 10.75, 10.4, 9.75, 9.3, 9.0]
    loops = [rings[-1]]
    wr = np.array([C.v[i] for i in rings[-1]]); wl = hand_local(wr)
    def row(frac, a_off=0.0):
        """frac 0 = wrist, 1 = knuckle line"""
        out = []
        for side in (1, -1):
            for k in range(9):
                i = k if side > 0 else 17 - k
                w0 = wl[i]
                w1 = np.array([ka[k], kb[k] * (1.0 if side > 0 else .98), side * 1.0])
                out.append(w0 * (1 - frac) + w1 * frac)
        top, bot = out[:9], out[9:]
        return top + bot[::-1]
    C.region = 'hand'
    fr = [.17, .36, .56, .76, .93]
    palm = []
    for f in fr:
        L = np.array(row(f)); W = np.array([H(*q) for q in L]); W = project(palm_sdf, W, 6, maxstep=.8); palm.append(W)
    # web line (shared finger bases)
    webp = []
    for side in (1, -1):
        for k in range(9):
            d = .55 if side > 0 else -.62
            if k % 2 == 0 and 0 < k < 8: d *= .55
            webp.append((web[k], kb[k] * 1.02 + (.05 if k == 0 else 0), d + .1))
    webp = webp[:9] + webp[9:][::-1]
    webw = np.array([H(*q) for q in webp])
    allv = [C.addv(W) for W in palm]; wv = C.addv(webw)
    loops = [rings[-1]] + allv + [wv]
    # thumb opening: side cells between loops 1..3 on the thumb edge (top idx 0 / bottom idx 17)
    TB = (1, 3)
    for r in range(len(loops) - 1):
        for c in range(18):
            c2 = (c + 1) % 18
            if c == 17 and TB[0] <= r < TB[1]: continue
            C.quad(loops[r][c], loops[r][c2], loops[r + 1][c2], loops[r + 1][c])
    C.palm_loops = loops
    # fingers -----------------------------------------------------------------------
    hz = SK.HAND_Z
    C.fingers = {}
    def finger(name, base6, fn, start):
        pts = SK.finger_points(name); r = np.array(SK.THUMB['r'] if name == 'thumb' else SK.FINGERS[name]['r']) * HS
        B = np.array([C.v[i] for i in base6])
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1); cum = np.concatenate([[0], np.cumsum(seg)])
        def at(s):
            k = min(np.searchsorted(cum, s, side='right') - 1, 2); k = max(k, 0); u = (s - cum[k]) / seg[k]
            c = pts[k] + (pts[k + 1] - pts[k]) * u; ax = SK.unit(pts[k + 1] - pts[k])
            if k + 1 < 3 and u > .75: ax = SK.unit(ax * (1 - (u - .75) * 2) + SK.unit(pts[k + 2] - pts[k + 1]) * (u - .75) * 2)
            if k > 0 and u < .25: ax = SK.unit(ax * (.5 + u * 2) + SK.unit(pts[k] - pts[k - 1]) * (.5 - u * 2))
            return c, ax
        j1, j2, L = cum[1], cum[2], cum[3]
        w1, w2 = r[1] * .62, r[2] * .55
        ss = [start, start + (j1 - w1 - start) * .55, j1 - w1, j1, j1 + w1, .5 * (j1 + j2), j2 - w2, j2, j2 + w2, L - r[3] * 1.25, L - r[3] * .55]
        loops = [list(base6)]
        for q, s in enumerate(ss):
            c, ax = at(s)
            up = SK.unit(hz - ax * (hz @ ax)) if name != 'thumb' else THUMB_UP(ax)
            sd = np.cross(up, ax); sd = sd if (sd @ (B[0] - B[2])) > 0 else -sd
            hexa = [(1, .62), (0, 1.0), (-1, .62), (-1, -.62), (0, -1.0), (1, -.62)]
            rr = r[min(int(np.searchsorted(cum, s, side='right') - 1), 2)]
            ring = np.array([c + sd * a * rr * 1.02 + up * b * rr * 1.08 for a, b in hexa])
            if q == 0:
                f = .35; ring = ring * (1 - f) + (B + (c - B.mean(0))) * f
            ring = project(fn, ring, 5, maxstep=.35)
            loops.append(C.addv(ring))
        C.region = 'finger'; C.rings(loops, closed=True)
        # tip cap: 6-gon -> 2 quads
        t = loops[-1]; tip = pts[-1]; ax = SK.unit(pts[-1] - pts[-2]); up = SK.unit(hz - ax * (hz @ ax)) if name != 'thumb' else THUMB_UP(ax)
        m1 = C.add(tip + up * r[3] * .28); m2 = C.add(tip - up * r[3] * .28)
        C.quad(t[0], t[1], m1, m2) if False else None
        C.quad(t[0], t[1], m1); C.quad(t[1], t[2], m1); C.quad(t[2], t[3], m2, m1); C.quad(t[3], t[4], m2); C.quad(t[4], t[5], m2); C.quad(t[5], t[0], m1, m2)
        C.tag('finger_' + name, [i for l in loops[1:] for i in l] + [m1, m2]); C.fingers[name] = loops
        # seam along the side facing the neighbour (hidden)
        seam_line(C, [l[2] for l in loops] + [m1]); seam_line(C, list(base6) + [base6[0]])
        return loops
    def THUMB_UP(ax):
        # thumb nail faces up/out: rotate the dorsal axis towards the thumb side
        v = SK.HAND_Z * .62 + SK.HAND_Y * .30 - SK.HAND_X * .45
        return SK.unit(v - ax * (v @ ax))
    for k, n in enumerate(FN):
        a = 2 * k; b6 = [wv[a], wv[a + 1], wv[a + 2], wv[17 - a - 2], wv[17 - a - 1], wv[17 - a]]
        finger(n, b6, finger_sdf(n), {'index': 2.55, 'middle': 2.65, 'ring': 2.6, 'pinky': 2.2}[n])
    # thumb base: loops 1..3 at idx 0 (top) and 17 (bottom): boundary 6 verts
    b6 = [loops[TB[1]][0], loops[TB[0] + 1][0], loops[TB[0]][0], loops[TB[0]][17], loops[TB[0] + 1][17], loops[TB[1]][17]]
    finger('thumb', b6, finger_sdf('thumb'), 1.9)
    # seams: inside of the arm (palmar/back), wrist ring stays connected
    seam_line(C, [r[13] for r in rings] + [l[13] for l in loops[1:]])
    C.wrist = rings[-1]
    return C

# ===================================================================== trousers
def build_trousers():
    C = new_cage(); fn = BS.trouser_sdf
    zr = [(102.6, 102.6, 102.6), (103.2, 103.2, 103.2), (100.4, 100.4, 100.4), (97.0, 96.8, 96.6), (93.0, 92.6, 92.2), (89.0, 88.2, 88.4), (85.6, 84.2, 85.2)]
    offs = [-.55, 0, 0, 0, 0, 0, 0]
    G = []; ang = np.arange(32) * 360 / 32; th = np.radians(ang); cf = np.cos(th)
    for (zf, zs, zb), o in zip(zr, offs):
        z = np.where(cf > 0, zs + (zf - zs) * cf ** 2, zs + (zb - zs) * cf ** 2)
        c0 = np.stack([np.zeros(32), np.full(32, -1.0), z], 1); D = np.stack([np.sin(th), np.cos(th), 0 * th], 1)
        G.append(C.addv(cast(fn, c0, D, 26, o, 200)))
    G = np.array(G); C.region = 'trousers'
    for r in range(len(G) - 1):
        for c in range(32):
            d = (c + 1) % 32; C.quad(G[r, c], G[r + 1, c], G[r + 1, d], G[r, d])
    for i in G[:, [0, 16]].ravel(): C.v[i][0] = 0
    # crotch strip
    strip = C.addv([(0, 4.4, 82.6), (0, .2, 81.4), (0, -5.0, 82.2)])
    zz = [81.6, 77.6, 73.4, 69.0, 64.6, 60.8, 57.8, 55.4, 53.3, 51.2, 49.1, 47.0, 44.6, 41.6, 38.4, 35.2, 32.2, 29.4]
    C.leg = {}
    for s in (1, -1):
        col = [c if s > 0 else (32 - c) % 32 for c in range(17)]
        top = [G[-1][c] for c in col] + strip[::-1]                     # front centre -> side -> back centre -> crotch
        assert len(top) == 20
        rings = [top]; tp = np.array([C.v[i] for i in top]) * [s, 1, 1]
        for k, z in enumerate(zz):
            t = (SK.HIP[2] - z) / (SK.HIP[2] - SK.KNEE[2]) if z >= SK.KNEE[2] else None
            c0 = SK.HIP + (SK.KNEE - SK.HIP) * t if t is not None else SK.KNEE + (SK.ANKLE - SK.KNEE) * ((SK.KNEE[2] - z) / (SK.KNEE[2] - SK.ANKLE[2]))
            c0 = np.array([c0[0], c0[1] - .2, z])
            # angles: 16 cells over the outside half (front centre -> back centre), 4 cells inside
            a0 = np.degrees(np.arctan2(tp[:, 0] - c0[0], tp[:, 1] - c0[1])); a0 = np.unwrap(np.radians(a0)); a0 = np.degrees(a0)
            even = a0[0] + np.arange(20) * 18.0
            even = -72 + 0 * even + np.arange(20) * 18.0 + 18
            w = smoothstep(0, 6, k + 1.0); a = np.radians(a0 * (1 - w) + even * w)
            D = np.stack([np.sin(a), np.cos(a), 0 * a], 1)
            drop = (np.cos(a - np.radians(-90)) * 0)                     # flat rings
            f = lambda P: np.maximum(BS.trouser_sdf(P), .12 - P[:, 0])
            R = cast(f, c0, D, 14, 0.0, 140)
            rings.append(C.addv(R * [s, 1, 1]))
        C.rings(rings, closed=True, flip=(s < 0)); C.leg['l' if s > 0 else 'r'] = rings
        C.tag('leg_' + ('l' if s > 0 else 'r'), rings[1:])
        seam_line(C, [r[18] for r in rings])                              # inseam
    seam_line(C, [G[r, 16] for r in range(len(G))]); seam_line(C, [G[-1, 16]] + strip[::-1] + [G[-1, 0]])
    seam_line(C, [G[r, 0] for r in range(len(G))])
    C.G = G; C.strip = strip; C.zz = zz
    return C

# ===================================================================== boots
def build_boot():
    """left boot upper: a sock of 20-segment rings turning at the ankle"""
    C = new_cage(); fn = BS.boot_sdf
    F = lambda p: BS.foot_to_world(np.asarray(p, float))
    ax = lambda v: BS.foot_to_world(np.asarray(v, float)) - BS.foot_to_world(np.zeros(3))
    lat = SK.unit(ax([1, 0, 0])); fwd = SK.unit(ax([0, 1, 0])); up = np.array([0, 0, 1.0])
    rings = []; ph = np.arange(20) * 2 * np.pi / 20
    def ring(center, e1, e2, off=0.0, n=160, tm=14):
        D = np.cos(ph)[:, None] * e1 + np.sin(ph)[:, None] * e2
        return cast(fn, center, D, tm, off, n)
    # shaft (index 0 = front, 5 = outside, 10 = back, 15 = inside)
    def legc(z):
        c = SK.KNEE + (SK.ANKLE - SK.KNEE) * ((SK.KNEE[2] - z) / (SK.KNEE[2] - SK.ANKLE[2])); return np.array([c[0], c[1] - .4, z])
    for z, o in ((29.6, -.55), (31.6, -.35), (31.9, .12), (30.8, .22), (28.4, .0), (25.0, 0), (21.6, 0), (18.4, 0), (15.8, 0)):
        rings.append(ring(legc(z), fwd, lat, o))
    C.top_rings = 4
    piv = np.array([.2, 7.6, 14.2])
    for a, dist in ((16, 9.6), (33, 9.6), (50, 9.4), (67, 9.0), (82, 8.8)):
        t = np.radians(a); dirn = np.array([0, -np.cos(t), -np.sin(t)])
        ctr = piv + dirn * dist * .80
        e1 = -ax(dirn); rings.append(ring(F(ctr), SK.unit(e1), lat, 0, 180, 18))
    for y in (8.6, 10.6, 12.4, 14.4, 16.6, 18.6):
        ctr = np.array([.3, y, 4.6 if y < 12 else 4.2]); rings.append(ring(F(ctr), up, lat))
    ids = [C.addv(R) for R in rings]
    C.region = 'boot'; C.rings(ids, closed=True, flip=False)
    tip = F([.45, 20.55, 4.0]); 
    G = C.cap_grid(ids[-1][:], flip=False)
    # push cap onto the surface
    capv = [i for i in np.unique(G) if i not in ids[-1]]
    W = project(fn, np.array([C.v[i] for i in capv]) + fwd * 1.6, 6, maxstep=1.0)
    for i, p in zip(capv, W): C.v[i] = p
    C.rings_ids = ids; C.tag('boot', ids)
    seam_line(C, [r[10] for r in ids]); 
    seam_line(C, ids[3] + [ids[3][0]])
    return C

def build_sole():
    """left sole: 13 stations heel->toe, closed cross section of 8 points (flexes at the ball)"""
    C = new_cage(); F = BS.foot_to_world
    O = BS.sole_outline(400); st = np.array([-8.75, -7.4, -4.6, -1.4, 2.0, 5.4, 8.2, 10.4, 12.4, 14.6, 17.0, 19.2, 20.75])
    def edge(y, sgn):
        side = O[:, 0] > 0.0 if sgn > 0 else O[:, 0] <= 0.0
        q = O[side]; o = np.argsort(q[:, 1]); return np.interp(y, q[o, 1], q[o, 0])
    loops = []
    for i, y in enumerate(st):
        r, l = edge(y, 1), edge(y, -1); m = .5 * (r + l); w = .5 * (r - l)
        toe = max(0, (y - 13.5) / 7.5); lift = 1.15 * toe ** 2; heel = smoothstep(-1.0, -7.5, y) * .35
        arch = .55 * np.exp(-.5 * ((y - 2.6) / 2.0) ** 2)
        z0 = arch + lift; z1 = 2.75 + lift * .55 + .5 * smoothstep(3, -4, y)
        yb = y + (0.35 if i == 0 else (-.45 if i == len(st) - 1 else 0))
        pts = [(m + w * .82, y, z1 + .35), (m + w * .99, y, z1), (m + w * 1.03, y, z0 + .55), (m + w * .93, yb, z0), (m - w * .93, yb, z0), (m - w * 1.03, y, z0 + .55), (m - w * .99, y, z1), (m - w * .82, y, z1 + .35)]
        loops.append(C.addv(F(np.array(pts))))
    C.region = 'sole'; C.rings(loops, closed=True, flip=False)
    for L, fl in ((loops[0], True), (loops[-1], False)):
        for a in range(3):
            q = (L[a], L[a + 1], L[6 - a], L[7 - a]); C.quad(*(q[::-1] if fl else q))
    C.loops = loops; C.tag('sole', loops)
    seam_line(C, [l[3] for l in loops]); seam_line(C, [l[4] for l in loops]); seam_line(C, [l[0] for l in loops]); seam_line(C, [l[7] for l in loops])
    for L in (loops[0], loops[-1]): seam_line(C, [L[3], L[4]]); seam_line(C, [L[0], L[7]])
    return C

PARTS = {n: (lambda f=f: orient(f())) for n, f in dict(torso=build_torso, arm_l=build_arm_hand, trousers=build_trousers, boot=build_boot, sole=build_sole).items()}

if __name__ == '__main__':
    import time
    for n, f in PARTS.items():
        t = time.time(); C = f(); print(n, len(C.v), 'verts', len(C.f), 'faces', round(time.time() - t, 1), 's')
