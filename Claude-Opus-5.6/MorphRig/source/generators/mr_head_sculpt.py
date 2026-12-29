"""MORPHRIG - head sculpt (implicit surface).

Head-local sculpt space, centimetres:  x = character left, y = forward, z = up,
origin = midpoint between the eyeball centres.
"""
import numpy as np
from mr_sdf import *

C0 = np.array([0.0, -6.6, -0.6])          # centre of the star-shaped base form

WIDE = 1.075                               # lateral scale of the landmark table
EYE_C = np.array([3.32, -0.72, 0.0]);  EYE_R = 1.52

# --- landmark table for the base form (half head, x>=0) ----------------------------------
SECTIONS = {
    11.75: [(0, -7.2)],
    10.7: [(0, -3.0), (2.9, -4.0), (4.4, -7.2), (3.2, -10.9), (0, -12.4)],
    8.2:  [(0, 0.05), (2.4, -0.45), (4.6, -2.4), (6.05, -5.6), (6.2, -9.0), (4.5, -13.0), (0, -15.2)],
    5.2:  [(0, 1.45), (2.3, 1.05), (4.5, -0.55), (6.1, -3.3), (6.95, -7.0), (6.9, -10.4), (4.9, -14.5), (0, -16.7)],
    2.4:  [(0, 1.55), (1.6, 1.5), (3.2, 1.05), (4.7, 0.0), (5.75, -1.9), (6.45, -4.6), (6.95, -8.0), (6.7, -11.4), (4.7, -14.9), (0, -16.9)],
    0.2:  [(0, 1.0), (1.4, 0.85), (5.35, -1.35), (6.3, -4.0), (6.7, -7.0), (6.5, -11.0), (4.3, -14.6), (0, -16.4)],
    -2.3: [(0, 1.45), (1.5, 1.35), (3.0, 1.0), (4.5, 0.05), (5.55, -1.45), (6.2, -4.0), (6.45, -6.6), (6.0, -10.4), (3.8, -13.5), (0, -14.9)],
    -4.8: [(0, 1.75), (1.4, 1.5), (2.8, 0.8), (4.15, -0.55), (5.2, -2.6), (5.75, -5.4), (5.4, -8.6)],
    -7.0: [(0, 1.75), (1.2, 1.55), (2.4, 0.75), (3.5, -0.75), (4.5, -3.2), (5.1, -5.9)],
    -9.0: [(0, 1.15), (1.2, 0.85), (2.3, 0.0), (3.3, -1.7), (4.2, -4.0)],
    -10.4: [(0, 1.35), (0.95, 1.05), (1.75, 0.15), (2.6, -1.5)],
    -11.5: [(0, -0.1), (1.0, -0.5)],
    -11.0: [(0, -2.6), (1.6, -3.0)],
    -10.0: [(0, -5.2), (3.0, -4.6)],
    -9.0001: [(3.4, -6.6), (0, -7.5)],
    -8.8: [(3.0, -9.5), (0, -10.5)],
}

class StarBase:
    def __init__(self, sections=SECTIONS, c=C0):
        pts = []
        for z, row in sections.items():
            for x, y in row:
                x = x * WIDE
                pts.append((x, y, z))
                if x > 0: pts.append((-x, y, z))
        P = np.array(pts, float) - c
        r = np.linalg.norm(P, axis=1); U = P / r[:, None]
        n = len(U)
        D = np.linalg.norm(U[:, None] - U[None], axis=2) ** 3
        A = np.zeros((n + 4, n + 4)); A[:n, :n] = D + np.eye(n) * 2e-3
        A[:n, n] = 1; A[:n, n + 1:] = U; A[n, :n] = 1; A[n + 1:, :n] = U.T
        b = np.concatenate([r, np.zeros(4)])
        self.w = np.linalg.solve(A, b); self.U = U; self.c = c
        # tabulate on lat/long grid for speed
        nt, nph = 361, 181
        th = np.linspace(-np.pi, np.pi, nt); ph = np.linspace(-np.pi / 2, np.pi / 2, nph)
        T, Ph = np.meshgrid(th, ph, indexing='ij')
        dirs = np.stack([np.sin(T) * np.cos(Ph), np.cos(T) * np.cos(Ph), np.sin(Ph)], -1).reshape(-1, 3)
        self.tab = self._eval(dirs).reshape(nt, nph); self.nt, self.nph = nt, nph
    def _eval(self, u):
        out = np.empty(len(u)); n = len(self.U)
        for i in range(0, len(u), 20000):
            q = u[i:i + 20000]
            d = np.linalg.norm(q[:, None] - self.U[None], axis=2) ** 3
            out[i:i + 20000] = d @ self.w[:n] + self.w[n] + q @ self.w[n + 1:]
        return out
    def radius(self, u):
        th = np.arctan2(u[:, 0], u[:, 1]); ph = np.arcsin(np.clip(u[:, 2], -1, 1))
        a = (th + np.pi) / (2 * np.pi) * (self.nt - 1); b = (ph + np.pi / 2) / np.pi * (self.nph - 1)
        i = np.clip(a.astype(int), 0, self.nt - 2); j = np.clip(b.astype(int), 0, self.nph - 2)
        fa = a - i; fb = b - j
        # cubic (Catmull-Rom) in both directions for smooth normals
        def w(t):
            return [0.5 * (-t + 2 * t * t - t ** 3), 0.5 * (2 - 5 * t * t + 3 * t ** 3), 0.5 * (t + 4 * t * t - 3 * t ** 3), 0.5 * (-t * t + t ** 3)]
        wa, wb = w(fa), w(fb); out = 0
        for k in range(4):
            ii = i + k - 1; ii = np.where(ii < 0, ii + self.nt - 1, np.where(ii > self.nt - 1, ii - self.nt + 1, ii))
            for l in range(4):
                jj = np.clip(j + l - 1, 0, self.nph - 1)
                out = out + wa[k] * wb[l] * self.tab[ii, jj]
        return out
    def __call__(self, P):
        Q = P - self.c; r = np.linalg.norm(Q, axis=1); u = Q / np.maximum(r, 1e-9)[:, None]
        return (r - self.radius(u)) * 0.92

BASE = StarBase()

# --- eyelid opening (angles about the eyeball centre, degrees) -----------------------------
# azimuth a: 0 = straight ahead, + = lateral; elevation b
UP_PTS = np.array([(-1.54, 0.64, -0.26), (-1.24, 0.92, 0.04), (-0.78, 0, 0.37), (-0.18, 0, 0.525), (0.42, 0, 0.535), (0.98, 0, 0.415), (1.36, 0, 0.27), (1.62, -0.12, 0.13)])
LO_PTS = np.array([(-1.54, 0.64, -0.26), (-1.20, 0.92, -0.40), (-0.62, 0, -0.545), (0.0, 0, -0.615), (0.58, 0, -0.565), (1.05, 0, -0.38), (1.40, 0, -0.12), (1.62, -0.12, 0.13)])
def _ang(p, r=EYE_R + 0.03):
    out = []
    for x, y, z in p:
        if y == 0: y = np.sqrt(max(r * r - x * x - z * z, 1e-4))
        out.append((np.arctan2(x, y), np.arctan2(z, np.hypot(x, y))))
    return np.array(out)
_u, _l = _ang(UP_PTS), _ang(LO_PTS)
B_UP = Curve1D(_u[:, 0], _u[:, 1]); B_LO = Curve1D(_l[:, 0], _l[:, 1])

def eye_angles(Q):
    q = Q - EYE_C
    return np.arctan2(q[:, 0], q[:, 1]), np.arctan2(q[:, 2], np.hypot(q[:, 0], q[:, 1])), np.linalg.norm(q, axis=1)

def eye_open(Q):
    """>0 inside the palpebral opening (approx cm)"""
    a, b, r = eye_angles(Q)
    d = np.minimum(B_UP(a) - b, b - B_LO(a)) * EYE_R
    d = np.where((a < _u[0, 0]) | (a > _u[-1, 0]), -0.2, d)
    return d

# --- lips -----------------------------------------------------------------------------------
LIP_CORNER = np.array([2.30, 0.72, -7.02])
def lip_curves():
    up = np.array([(0, 1.99, -6.70), (0.50, 2.03, -6.62), (1.1, 1.72, -6.70), (1.75, 1.22, -6.87), LIP_CORNER])
    lo = np.array([(0, 1.84, -7.50), (0.55, 1.80, -7.50), (1.15, 1.52, -7.41), (1.78, 1.10, -7.21), LIP_CORNER])
    return up, lo

def head_sdf(P, eyes=True, detail=True):
    X = P.copy(); X[:, 0] = np.abs(X[:, 0])
    d = BASE(X)
    # neck -------------------------------------------------------------------------------
    nk = capsule(X, (0, -9.0, -6.5), (0, -10.6, -20.0), 4.35, 4.75)
    nk = smin(nk, capsule(X, (0, -6.6, -12.6), (0, -6.6, -20), 2.3, 2.7), 2.0)         # throat
    d = smin(d, nk, 1.9)
    if detail:
        scm = tube(X, [(4.9, -9.8, -5.2), (3.9, -8.2, -10.5), (2.0, -5.7, -16.5), (0.9, -4.7, -19.5)], [0.7, 0.85, 0.7, 0.55])
        d = smin(d, scm, 1.5)
    # soft tissue planes ------------------------------------------------------------------
    d -= 0.16 * gauss(X, (4.9, -0.6, -2.0), (1.5, 1.5, 1.0))                           # cheekbone
    d -= 0.10 * gauss(X, (3.0, 1.2, -3.2), (1.3, 1.3, 1.3))                            # apple of cheek
    d += 0.07 * gauss(X, (4.7, -1.8, -5.6), (1.3, 1.6, 1.5))                           # hollow under cheekbone
    d += 0.10 * gauss(X, (5.9, -2.6, 2.6), (1.0, 1.6, 1.6))                            # temple
    # orbit
    d += 0.62 * gauss(X, (2.9, 0.9, 0.45), (1.25, 1.6, 0.80))
    d += 0.42 * gauss(X, (1.55, 1.0, 0.25), (0.55, 1.2, 0.95))                         # inner corner beside the nose root
    d += 0.25 * gauss(X, (4.6, -0.4, 0.35), (0.9, 1.4, 0.8))
    # brow ridge
    d -= 0.20 * np.maximum(seg_gauss(X, (1.0, 1.75, 1.75), (3.6, 1.3, 2.15), 0.62), seg_gauss(X, (3.6, 1.3, 2.15), (5.1, -0.2, 1.75), 0.60))
    # nose ----------------------------------------------------------------------------------
    br = tube(X, [(0, 0.72, 1.3), (0, 0.80, 0.2), (0, 1.52, -1.5), (0, 2.45, -3.1)], [0.62, 0.58, 0.62, 0.70], 0.3)
    d = smin(d, br, 1.15)
    tip = ellipsoid(X, (0, 2.74, -3.62), (0.84, 0.86, 0.72))
    al = ellipsoid(X, (1.13, 1.78, -4.02), (0.54, 0.86, 0.56), rot_xyz(-16, 0, 12))
    nose = smin(tip, al, 0.70)
    nose = smin(nose, capsule(X, (0, 2.78, -4.12), (0, 1.70, -4.74), 0.27, 0.36), 0.30)  # columella
    d = smin(d, nose, 0.50)
    d += 0.10 * gauss(X, (1.74, 1.70, -3.95), (0.20, 0.8, 0.50))                         # alar groove
    d += 0.05 * gauss(X, (0.86, 2.75, -3.70), (0.18, 0.6, 0.45))                         # tip / ala break
    nost = ellipsoid(X, (0.60, 2.12, -4.70), (0.26, 0.60, 0.42), rot_xyz(22, 12, 14))
    d = ssub(d, nost, 0.14)
    # mouth -----------------------------------------------------------------------------------
    d -= 0.10 * gauss(X, (0, 1.6, -6.6), (2.2, 1.6, 1.4))                                 # muzzle
    d += 0.13 * seg_gauss(X, (0, 2.0, -5.05), (0, 2.05, -5.9), 0.28)                       # philtrum groove
    d -= 0.07 * seg_gauss(X, (0.42, 1.95, -5.0), (0.52, 2.05, -6.05), 0.20)                # philtral ridge
    up, lo = lip_curves()
    ul = tube(X, catmull(up, 13), np.interp(np.linspace(0, 1, 13), [0, .25, .6, 1], [0.35, 0.36, 0.29, 0.09]), 0.1)
    ll = tube(X, catmull(lo, 13), np.interp(np.linspace(0, 1, 13), [0, .3, .65, 1], [0.46, 0.45, 0.34, 0.09]), 0.1)
    d = smin(d, ul, 0.22); d = smin(d, ll, 0.26)
    d += 0.17 * gauss(X, (0, 1.7, -8.62), (1.5, 1.2, 0.36))                                # mentolabial sulcus
    # parting line
    part = catmull(np.array([(0, 2.35, -7.03), (0.5, 2.30, -7.00), (1.15, 1.90, -7.02), (1.8, 1.35, -7.03), (2.36, 0.74, -7.05)]), 14)
    d += 0.20 * poly_gauss(X, part, 0.085)
    d += 0.10 * gauss(X, (2.58, 0.52, -7.08), (0.35, 0.6, 0.35))                            # corner dimple
    d += 0.07 * poly_gauss(X, [(1.75, 1.6, -4.5), (2.45, 1.1, -5.6), (3.0, 0.55, -6.8)], 0.25)  # nasolabial fold (soft)
    d -= 0.14 * gauss(X, (0, 1.4, -10.2), (1.0, 1.0, 0.8))                                 # chin pad
    # eyelids ---------------------------------------------------------------------------------
    a, b, r = eye_angles(X)
    lid = r - (EYE_R + 0.155)
    d = smin(d, lid, 0.34)
    crease_b = B_UP(np.clip(a, _u[0, 0] + .1, _u[-1, 0] - .1)) + 0.30
    front = smoothstep(-1.35, -0.7, a) * (1 - smoothstep(1.05, 1.6, a)) * (r < 2.4)
    d += 0.13 * np.exp(-0.5 * (((b - crease_b) * EYE_R) / 0.075) ** 2) * front * np.exp(-0.5 * ((r - 1.55) / 0.35) ** 2)
    if eyes:
        cone = -eye_open(X)
        cone = np.where((r < 2.6), cone, 1.0)
        d = smax(d, -np.maximum(cone, (r - 2.6)), 0.05)
        d = ssub(d, r - (EYE_R + 0.01), 0.02)
    return d

def ear_note():
    return 'ears are built from an explicit height field in mr_head.py'

if __name__ == '__main__':
    import sys, time
    t = time.time()
    h = float(sys.argv[1]) if len(sys.argv) > 1 else 0.14
    v, q = surface_nets(head_sdf, (-9, -19, -17), (9, 6, 13.5), h, 6)
    print('nets', len(v), len(q), round(time.time() - t, 1))
    np.savez(sys.argv[2] if len(sys.argv) > 2 else 'head_sculpt.npz', v=v, q=q)
