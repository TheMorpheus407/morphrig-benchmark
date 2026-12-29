"""MORPHRIG - hair: swept undercut made of textured strips grown over the scalp, front lock on a bone chain,
eyelash strips.  Head-local sculpt space (cm).  Every strip carries UVs into the hair atlas (mr_tex_hair)."""
import numpy as np
from mr_sdf import *
import mr_head_sculpt as HS, mr_skeleton as SK
from mr_topo import Cage

# atlas columns (u0,u1): 0..3 dense clumps, 4 wispy, 5 fine ; lashes live in the last column (see mr_tex_hair)
CLUMPS = [(0.00, .16), (.16, .32), (.32, .48), (.48, .64), (.64, .76), (.76, .86)]
LASH_U = (.86, 1.0)

def scalp(P): return HS.BASE(P)

def surf(u):
    u = np.asarray(u, float); u = u / np.linalg.norm(u, axis=-1, keepdims=True); return HS.C0 + u * HS.BASE.radius(np.atleast_2d(u)).reshape(u.shape[:-1] + (1,))

def scalp_pt(x, y):
    """top-of-head point with given x,y"""
    z = np.linspace(13, -2, 301); P = np.stack([np.full(301, x), np.full(301, y), z], 1); d = scalp(P); k = max(int(np.argmax(d < 0)), 1); a, b = d[k - 1], d[k]
    return np.array([x, y, z[k - 1] + (z[k] - z[k - 1]) * a / (a - b)])

def _n(v): return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)

def grow_many(P0, D0, L, lift, h_end, stick, grav, field, sink=.10, steps=40):
    """integrate all guides together. Hair leaves the scalp at the root (sunk a little), rises to `lift`, settles at `h_end`"""
    P = np.array(P0, float); D = _n(np.array(D0, float)); m = len(P); L, lift, h_end, stick, grav = [np.broadcast_to(np.asarray(x, float), (m,)) for x in (L, lift, h_end, stick, grav)]
    G = normals(scalp, P, .05); P = P - G * sink; pts = [P.copy()]; nr = [G]; ds = (L / steps)[:, None]
    for k in range(1, steps + 1):
        t = k / steps; F = field(P); D = _n(D + .22 * F + np.array([0, 0, -1.0]) * (grav * t * .22)[:, None]); P = P + D * ds
        v = scalp(P); G = normals(scalp, P, .05); rise = smoothstep(0, .30, t); h = lift * rise * (1 - smoothstep(.45, 1.0, t)) + h_end * smoothstep(.10, 1.0, t) + .02
        dv = h - v; P = P + G * (np.where(dv > 0, dv * min(1.0, .35 + t * 2), dv * stick * (1 - t) ** .5))[:, None]; D = _n(_n(P - pts[-1]) * .5 + D * .5); pts.append(P.copy()); nr.append(G)
    return np.array(pts).transpose(1, 0, 2), np.array(nr).transpose(1, 0, 2)

def res(pts, nr, n):
    Q = resample_arclen(pts, n); s = np.linspace(0, len(pts) - 1, n); return Q, _n(np.stack([np.interp(s, np.arange(len(pts)), nr[:, i]) for i in range(3)], 1))

def strip(C, uv, Q, N, width, col, v0=0.0, v1=1.0, arch=.22, tip=.35, root=.55, nw=5, twist=0.0, rng=None, bone=0.0):
    """ribbon of nw x len(Q) verts"""
    n = len(Q); T = np.gradient(Q, axis=0); T /= np.linalg.norm(T, axis=1, keepdims=True); ids = []
    u0, u1 = CLUMPS[col]
    if rng is not None and rng.random() < .5: u0, u1 = u1, u0
    for i in range(n):
        t = i / (n - 1); w = width * np.interp(t, [0, .22, .6, .85, 1], [root, 1.0, 1.0, .78, tip]); side = np.cross(T[i], N[i]); side = SK.unit(side); nn = np.cross(side, T[i]); a = twist * t
        side, nn = side * np.cos(a) + nn * np.sin(a), nn * np.cos(a) - side * np.sin(a)
        row = []
        for j in range(nw):
            s = 2 * j / (nw - 1) - 1; row.append(C.add(Q[i] + side * s * w * .5 - nn * (s * s) * arch * w * .5))
        ids.append(row)
    ids = np.array(ids)
    for i in range(n - 1):
        for j in range(nw - 1):
            C.quad(ids[i, j], ids[i, j + 1], ids[i + 1, j + 1], ids[i + 1, j])
            f = lambda a, b: (u0 + (u1 - u0) * b / (nw - 1), 1 - (v0 + (v1 - v0) * a / (n - 1)))
            uv.append(np.array([f(i, j), f(i, j + 1), f(i + 1, j + 1), f(i + 1, j)]))
    C.strips.append((ids, bone)); return ids

def flow(P):
    """preferred hair direction: sweep to the character's right and back, falling at the side"""
    x, y = P[:, 0], P[:, 1]; back = smoothstep(1.0, -7.0, y); side = smoothstep(-3.5, -7.0, x)
    return _n(np.stack([-1.0 + .55 * back, .10 - 1.15 * back, -.05 - .75 * side], 1))

def scalp_pts(X, Y): return np.array([scalp_pt(x, y) for x, y in zip(X, Y)])

def build(seed=4):
    rng = np.random.default_rng(seed); C = Cage(); C.seams = set(); C.strips = []; uv = []; C.region = 'hair'; U = rng.uniform
    # ---- under layers: combed sides below the top hair (right side round to the back)
    comb = lambda P: _n(np.stack([np.zeros(len(P)), np.full(len(P), -.65), np.full(len(P), -1.0)], 1))
    for r, (ph, L, cnt) in enumerate(((.60, 4.6, 15), (.78, 5.4, 14), (.95, 6.4, 12))):
        th = np.radians(-30 - 11.2 * np.arange(cnt) - 4 * r); u = np.stack([np.sin(th) * np.cos(ph), np.cos(th) * np.cos(ph), np.full(cnt, np.sin(ph))], 1); P = surf(u)
        A, B = grow_many(P, comb(P), L * U(.85, 1.12, cnt), .16 + .10 * r, .05, .9, .3, comb)
        for k in range(cnt): Q, N = res(A[k], B[k], 6); strip(C, uv, Q, N, 3.0, int(rng.integers(0, 4)), 0, .95, arch=.18, tip=.35, root=.6, nw=4, rng=rng)
    # ---- top: rows from the right side up to the parting, each covering the one below
    rows = [(-3.4, 7.4, .60, .18), (-2.0, 9.2, 1.00, .34), (-.6, 11.2, 1.45, .52), (.8, 13.2, 1.95, .72), (2.0, 14.6, 2.40, .92), (2.75, 15.4, 2.75, 1.05)]
    for ri, (x0, L, lift, he) in enumerate(rows):
        m = 12 - (ri > 3); Y = np.linspace(.25, -13.0 + .7 * ri, m) + U(-.25, .25, m); X = x0 + U(-.3, .3, m); Y = np.minimum(Y, .42 - .055 * X * X); P = scalp_pts(X, Y); f = flow(P); G = normals(scalp, P, .05); back = smoothstep(1.0, -7.0, Y)
        D0 = G * (1.15 - .55 * back)[:, None] + f * .55 + np.stack([0 * back, .35 * (1 - back), 0 * back], 1)
        A, B = grow_many(P, D0, L * (1 - .20 * back) * U(.90, 1.10, m), lift * (1 - .30 * back), he, .75, .55, flow)
        for k in range(m): Q, N = res(A[k], B[k], 11); strip(C, uv, Q, N, U(2.3, 3.0), int(rng.integers(0, 4)), 0, 1, arch=.30, tip=.38, root=.50, rng=rng, twist=U(-.25, .25))
    # ---- crown / back
    m = 13; th = np.radians(140 + 12.5 * np.arange(m)); P = surf(np.stack([np.sin(th) * .55, np.cos(th) * .55, np.full(m, .95)], 1)); fl = lambda P: _n(np.broadcast_to(np.array([-.35, -.75, -.75]), P.shape)); A, B = grow_many(P, fl(P), U(8.0, 10.0, m), .75, .22, .85, .5, fl)
    for k in range(m): Q, N = res(A[k], B[k], 9); strip(C, uv, Q, N, 2.9, int(rng.integers(0, 4)), 0, 1, arch=.22, tip=.35, root=.5, rng=rng)
    # ---- front lock on the bone chain
    ch = SK.HAIR_CHAIN - SK.HEAD_ORIGIN; roots = [(-1.2, .20), (-2.4, .02), (-3.4, -.45), (-.1, .30), (-4.2, -1.0), (-1.9, -.7)]
    for k, (x, y) in enumerate(roots):
        p = scalp_pt(x, y); g = normals(scalp, p[None], .05)[0]; off = np.array([U(-.5, .5), U(-.5, .5), 0]) * .8
        e = [p - g * .1, p + g * (1.35 + .15 * k) + np.array([-.9, .55, .1]), ch[0] + off * .5 + (.2, .35, .35), ch[1] + off, ch[2] + off * .9, ch[3] + off * .5 + np.array([.2, 0, U(-.6, 1.6)])]
        Q = resample_arclen(catmull(np.array(e), 60), 13); N = normals(scalp, Q, .05); N = _n(N * .8 + np.array([-.5, .6, 0]) * .4)
        strip(C, uv, Q, N, [1.9, 1.7, 1.8, 1.4, 1.6, 1.5][k], [0, 1, 2, 4, 3, 5][k], 0, 1, arch=.34, tip=.22, root=.5, rng=rng, twist=U(-.4, .4), bone=1.0)
    # ---- flyaways
    m = 9; X, Y = U(-3, 2, m), U(-9, -.5, m); P = scalp_pts(X, Y); f = flow(P); G = normals(scalp, P, .05); A, B = grow_many(P, G + f * .6, U(10, 14, m), 2.9, 1.3, .5, .5, flow)
    for k in range(m): Q, N = res(A[k], B[k], 9); strip(C, uv, Q, N, 1.5, 5, 0, 1, arch=.1, tip=.2, root=.5, nw=3, rng=rng)
    C.uv = uv; return C

def lashes(rim_out, rim_in, center):
    """upper + lower lash strips. rim_out: (20,3) outer lid margin ring (k=0 medial .. 10 lateral .. ), returns cage, uv, driver ids (ring index per vertex)"""
    C = Cage(); C.seams = set(); uv = []; drv = []; C.region = 'lash'; u0, u1 = LASH_U
    def one(ks, L, up, v0, v1):
        rows = []
        for a, k in enumerate(ks):
            t = a / (len(ks) - 1); i0 = int(np.floor(k)) % 20; f = k - np.floor(k); p = rim_out[i0] * (1 - f) + rim_out[(i0 + 1) % 20] * f; q = rim_in[i0] * (1 - f) + rim_in[(i0 + 1) % 20] * f
            out = SK.unit(p - center); s = np.sin(np.pi * np.clip(.08 + .92 * t, 0, 1)) ** .4; ln = L * (.45 + .55 * s + (.35 * t if up > 0 else 0)); lat = np.array([1.0, 0, 0]) * (t - .42) * (1.1 if up > 0 else .8)
            m = p + (out * .62 + np.array([0, 0, .28 * up]) + lat * .45) * ln * .55; e = p + (out * .80 + np.array([0, 0, .95 * up]) + lat * .8) * ln
            r = [C.add(p * .6 + q * .4), C.add(m), C.add(e)]; drv.extend([k] * 3); rows.append(r)
        for a in range(len(ks) - 1):
            for j in range(2):
                C.quad(rows[a][j], rows[a + 1][j], rows[a + 1][j + 1], rows[a][j + 1]); U = lambda b: u0 + .004 + (u1 - u0 - .008) * b / (len(ks) - 1); W = lambda c: v0 + (v1 - v0) * c / 2
                uv.append(np.array([(U(a), W(j)), (U(a + 1), W(j)), (U(a + 1), W(j + 1)), (U(a), W(j + 1))]))
    one(np.linspace(.8, 10.0, 13), .82, 1, .52, .98); one(np.linspace(19.0, 11.0, 10), .38, -1, .04, .46)
    C.uv = uv; C.drv = np.array(drv); return C

if __name__ == '__main__':
    C = build(); print('hair verts', len(C.v), 'tris', sum(len(q) - 2 for q in C.f), 'strips', len(C.strips))
