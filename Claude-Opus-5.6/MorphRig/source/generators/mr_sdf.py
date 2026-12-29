"""MORPHRIG - tiny implicit-surface sculpting toolkit (numpy only).

Every primitive takes P (N,3) and returns the (approximate) signed distance (N,).
Negative = inside.  Units are whatever the caller uses (centimetres for sculpts).
"""
import numpy as np
from concurrent.futures import ThreadPoolExecutor

F = np.float64

# ---------------------------------------------------------------- combinators

def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b * (1 - h) + a * h - k * h * (1 - h)

def smax(a, b, k):
    return -smin(-a, -b, k)

def ssub(a, b, k):
    """a minus b"""
    return -smin(-a, b, k)

def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)

def lerp(a, b, t):
    return a + (b - a) * t

# ---------------------------------------------------------------- transforms

def rot_xyz(rx=0.0, ry=0.0, rz=0.0):
    rx, ry, rz = np.radians([rx, ry, rz])
    cx, sx, cy, sy, cz, sz = np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry), np.cos(rz), np.sin(rz)
    X = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Z @ Y @ X

def local(P, c, R=None):
    Q = P - np.asarray(c, F)
    return Q if R is None else Q @ R          # R columns = local axes in world

def frame(zaxis, xhint=(1, 0, 0)):
    z = np.asarray(zaxis, F); z = z / np.linalg.norm(z)
    x = np.asarray(xhint, F); x = x - z * (x @ z); x = x / np.linalg.norm(x)
    y = np.cross(z, x)
    return np.stack([x, y, z], 1)

# ---------------------------------------------------------------- primitives

def sphere(P, c, r):
    return np.linalg.norm(P - np.asarray(c, F), axis=1) - r

def ellipsoid(P, c, r, R=None):
    Q = local(P, c, R); r = np.asarray(r, F)
    k0 = np.linalg.norm(Q / r, axis=1)
    k1 = np.linalg.norm(Q / (r * r), axis=1)
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-9)

def capsule(P, a, b, ra, rb=None):
    """round cone (linear radius)"""
    a = np.asarray(a, F); b = np.asarray(b, F); rb = ra if rb is None else rb
    ab = b - a; L2 = ab @ ab
    t = np.clip(((P - a) @ ab) / L2, 0, 1)
    return np.linalg.norm(P - a - t[:, None] * ab, axis=1) - (ra + (rb - ra) * t)

def tube(P, pts, radii, k=0.0):
    """poly-capsule; pts (M,3), radii (M,)"""
    pts = np.asarray(pts, F); radii = np.asarray(radii, F)
    d = None
    for i in range(len(pts) - 1):
        di = capsule(P, pts[i], pts[i + 1], radii[i], radii[i + 1])
        d = di if d is None else (np.minimum(d, di) if k <= 0 else smin(d, di, k))
    return d

def box(P, c, h, r=0.0, R=None):
    Q = np.abs(local(P, c, R)) - (np.asarray(h, F) - r)
    return np.linalg.norm(np.maximum(Q, 0), axis=1) + np.minimum(Q.max(axis=1), 0) - r

def cyl(P, c, r, h, R=None, rr=0.0):
    """capped cylinder along local z, half height h"""
    Q = local(P, c, R)
    dx = np.hypot(Q[:, 0], Q[:, 1]) - (r - rr); dz = np.abs(Q[:, 2]) - (h - rr)
    return np.minimum(np.maximum(dx, dz), 0) + np.hypot(np.maximum(dx, 0), np.maximum(dz, 0)) - rr

def torus(P, c, R0, r, R=None):
    Q = local(P, c, R)
    return np.hypot(np.hypot(Q[:, 0], Q[:, 1]) - R0, Q[:, 2]) - r

def halfspace(P, c, n):
    n = np.asarray(n, F); n = n / np.linalg.norm(n)
    return (P - np.asarray(c, F)) @ n

def gauss(P, c, s, R=None):
    """anisotropic gaussian falloff (1 at centre) - used as additive 'brush' : d -= A*gauss()"""
    Q = local(P, c, R) / np.asarray(s, F)
    return np.exp(-0.5 * np.einsum('ij,ij->i', Q, Q))

def seg_gauss(P, a, b, s):
    a = np.asarray(a, F); b = np.asarray(b, F); ab = b - a
    t = np.clip(((P - a) @ ab) / (ab @ ab), 0, 1)
    d = np.linalg.norm(P - a - t[:, None] * ab, axis=1)
    return np.exp(-0.5 * (d / s) ** 2)

def poly_gauss(P, pts, s):
    out = np.zeros(len(P))
    for i in range(len(pts) - 1):
        out = np.maximum(out, seg_gauss(P, pts[i], pts[i + 1], s))
    return out

# ---------------------------------------------------------------- splines

def catmull(pts, n, closed=False):
    """centripetal-ish Catmull-Rom resample to n points (uniform parameter)"""
    pts = np.asarray(pts, F); m = len(pts)
    if closed:
        t = np.linspace(0, m, n, endpoint=False)
    else:
        t = np.linspace(0, m - 1, n)
    i = np.floor(t).astype(int)
    if not closed:
        i = np.minimum(i, m - 2)
    f = (t - i)[:, None]
    def g(j):
        if closed:
            return pts[j % m]
        out = pts[np.clip(j, 0, m - 1)].copy()
        lo = j < 0; hi = j > m - 1
        out[lo] = 2 * pts[0] - pts[1]
        out[hi] = 2 * pts[-1] - pts[-2]
        return out
    p0, p1, p2, p3 = g(i - 1), g(i), g(i + 1), g(i + 2)
    return 0.5 * ((2 * p1) + (-p0 + p2) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f ** 2 + (-p0 + 3 * p1 - 3 * p2 + p3) * f ** 3)

def resample_arclen(pts, n, closed=False):
    pts = np.asarray(pts, F)
    if closed:
        pts = np.vstack([pts, pts[:1]])
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    u = np.linspace(0, s[-1], n, endpoint=not closed)
    return np.stack([np.interp(u, s, pts[:, k]) for k in range(pts.shape[1])], 1)

class Curve1D:
    """monotone-ish cubic (Catmull / finite difference) interpolation of y(x), x increasing"""
    def __init__(self, xs, ys):
        self.x = np.asarray(xs, F); self.y = np.asarray(ys, F)
        d = np.diff(self.y, axis=0) / (np.diff(self.x) if self.y.ndim == 1 else np.diff(self.x)[:, None])
        m = np.zeros_like(self.y)
        m[1:-1] = 0.5 * (d[1:] + d[:-1]); m[0] = d[0]; m[-1] = d[-1]
        if self.y.ndim == 1:                      # Fritsch-Carlson limiter keeps it overshoot free
            for i in range(len(d)):
                if abs(d[i]) < 1e-12:
                    m[i] = m[i + 1] = 0
                else:
                    a, b = m[i] / d[i], m[i + 1] / d[i]
                    if a < 0: m[i] = 0; a = 0
                    if b < 0: m[i + 1] = 0; b = 0
                    s = a * a + b * b
                    if s > 9:
                        t = 3 / np.sqrt(s); m[i] = t * a * d[i]; m[i + 1] = t * b * d[i]
        self.m = m
    def __call__(self, q):
        q = np.asarray(q, F)
        i = np.clip(np.searchsorted(self.x, q, side='right') - 1, 0, len(self.x) - 2)
        h = self.x[i + 1] - self.x[i]
        t = np.clip((q - self.x[i]) / h, 0, 1)
        if self.y.ndim > 1:
            t = t[..., None]; h = h[..., None]
        t2, t3 = t * t, t * t * t
        return (2 * t3 - 3 * t2 + 1) * self.y[i] + (t3 - 2 * t2 + t) * h * self.m[i] + (-2 * t3 + 3 * t2) * self.y[i + 1] + (t3 - t2) * h * self.m[i + 1]

# ---------------------------------------------------------------- noise

def _hash3(ix, iy, iz, seed):
    n = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 + iz.astype(np.int64) * 2147483647 + seed * 1274126177) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = (n ^ (n >> 16)) & 0xFFFFFFFF
    return n / 4294967295.0

def vnoise(P, seed=0):
    """value noise in [-1,1]"""
    i = np.floor(P).astype(np.int64); f = P - i
    u = f * f * f * (f * (f * 6 - 15) + 10)
    r = 0
    for dx in (0, 1):
        wx = u[:, 0] if dx else 1 - u[:, 0]
        for dy in (0, 1):
            wy = u[:, 1] if dy else 1 - u[:, 1]
            for dz in (0, 1):
                wz = u[:, 2] if dz else 1 - u[:, 2]
                r = r + wx * wy * wz * _hash3(i[:, 0] + dx, i[:, 1] + dy, i[:, 2] + dz, seed)
    return r * 2 - 1

def fbm(P, octaves=4, lac=2.03, gain=0.5, seed=0):
    a, s, o = 1.0, 0.0, 0.0
    Q = P.copy()
    for k in range(octaves):
        o = o + a * vnoise(Q, seed + k * 17); s += a
        a *= gain; Q = Q * lac + 13.7
    return o / s

# ---------------------------------------------------------------- evaluation helpers

def peval(fn, P, chunk=60000, workers=16):
    """threaded evaluation"""
    P = np.asarray(P, F)
    if len(P) <= chunk:
        return fn(P)
    parts = [P[i:i + chunk] for i in range(0, len(P), chunk)]
    with ThreadPoolExecutor(workers) as ex:
        return np.concatenate(list(ex.map(fn, parts)))

def grad(fn, P, h=0.02):
    P = np.asarray(P, F); n = len(P)
    E = np.eye(3) * h
    Q = np.concatenate([P + E[0], P - E[0], P + E[1], P - E[1], P + E[2], P - E[2]])
    v = peval(fn, Q)
    g = np.stack([v[0:n] - v[n:2 * n], v[2 * n:3 * n] - v[3 * n:4 * n], v[4 * n:5 * n] - v[5 * n:6 * n]], 1) / (2 * h)
    return g

def project(fn, P, it=6, h=0.02, maxstep=1.0, relax=1.0):
    """walk points onto the zero level set"""
    P = np.array(P, F)
    for _ in range(it):
        g = grad(fn, P, h); d = peval(fn, P)
        g2 = np.maximum(np.einsum('ij,ij->i', g, g), 0.05)
        st = np.clip(relax * d / g2, -maxstep, maxstep)
        P -= st[:, None] * g
    return P

def normals(fn, P, h=0.02):
    g = grad(fn, P, h)
    return g / np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-12)

# ---------------------------------------------------------------- surface nets

def surface_nets(fn, lo, hi, h, coarse=4):
    """Return (verts, quads) of the zero set. Sparse: only blocks near the surface are evaluated finely."""
    lo = np.asarray(lo, F); hi = np.asarray(hi, F)
    n = np.ceil((hi - lo) / (h * coarse)).astype(int) * coarse + 1
    cn = (n - 1) // coarse + 1
    cg = np.stack(np.meshgrid(*[np.arange(c) for c in cn], indexing='ij'), -1).reshape(-1, 3)
    cv = peval(fn, lo + cg * h * coarse).reshape(cn)
    V = np.repeat(np.repeat(np.repeat(cv, coarse, 0), coarse, 1), coarse, 2)[:n[0], :n[1], :n[2]].astype(np.float32)
    near = np.abs(cv) < h * coarse * 2.2
    m = np.zeros(n, bool)
    idx = np.argwhere(near)
    lohi = coarse
    for dx in range(-lohi, lohi + 1):
        pass
    # dilate marks to fine nodes
    mark = np.zeros([c + 2 for c in cn], bool); mark[1:-1, 1:-1, 1:-1] = near
    dil = mark.copy()
    for ax in range(3):
        dil |= np.roll(mark, 1, ax) | np.roll(mark, -1, ax)
        mark = dil.copy()
    dil = dil[1:-1, 1:-1, 1:-1]
    m = np.repeat(np.repeat(np.repeat(dil, coarse, 0), coarse, 1), coarse, 2)[:n[0], :n[1], :n[2]]
    fi = np.argwhere(m)
    V[m] = peval(fn, lo + fi * h)
    S = V < 0
    # cells with sign change
    c = S[:-1, :-1, :-1].astype(np.int8)
    acc = np.zeros(np.array(n) - 1, np.int8)
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                acc += S[dx:n[0] - 1 + dx, dy:n[1] - 1 + dy, dz:n[2] - 1 + dz]
    act = (acc > 0) & (acc < 8)
    ci = np.argwhere(act)
    vid = -np.ones(act.shape, np.int64); vid[act] = np.arange(len(ci))
    psum = np.zeros((len(ci), 3)); cnt = np.zeros(len(ci))
    corners = [(a, b, c_) for a in (0, 1) for b in (0, 1) for c_ in (0, 1)]
    edges = [(p, q) for p in corners for q in corners if sum(abs(np.subtract(p, q))) == 1 and p < q]
    for p, q in edges:
        vp = V[ci[:, 0] + p[0], ci[:, 1] + p[1], ci[:, 2] + p[2]]
        vq = V[ci[:, 0] + q[0], ci[:, 1] + q[1], ci[:, 2] + q[2]]
        x = (vp < 0) != (vq < 0)
        t = np.where(x, vp / np.where(x, vp - vq, 1), 0)
        pt = np.asarray(p) + t[:, None] * (np.asarray(q) - np.asarray(p))
        psum += np.where(x[:, None], pt, 0); cnt += x
    verts = lo + (ci + psum / cnt[:, None]) * h
    quads = []
    for ax in range(3):
        u, v = (ax + 1) % 3, (ax + 2) % 3
        sl0 = [slice(1, -1)] * 3; sl0[ax] = slice(0, -1)
        sl1 = [slice(1, -1)] * 3; sl1[ax] = slice(1, None)
        a = S[tuple(sl0)]; b = S[tuple(sl1)]
        e = np.argwhere(a != b)
        if len(e) == 0:
            continue
        flip = a[e[:, 0], e[:, 1], e[:, 2]]
        base = e.copy(); base[:, u] += 1; base[:, v] += 1
        def cell(du, dv):
            q = base.copy(); q[:, u] += du; q[:, v] += dv
            return vid[q[:, 0], q[:, 1], q[:, 2]]
        q = np.stack([cell(-1, -1), cell(0, -1), cell(0, 0), cell(-1, 0)], 1)
        q[~flip] = q[~flip][:, ::-1]
        quads.append(q)
    quads = np.concatenate(quads)
    quads = quads[(quads >= 0).all(1)]
    return verts, quads
