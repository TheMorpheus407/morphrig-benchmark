"""MORPHRIG - body sculpt (implicit surfaces), body space centimetres (x left, y forward, z up)."""
import numpy as np
from mr_sdf import *
import mr_skeleton as SK

# ------------------------------------------------------------------ section lofts

class LoftZ:
    """stack of super-elliptic horizontal sections.  rows: z, cx, cy, half width, front depth, back depth, exponent"""
    def __init__(self, rows):
        R = np.array(sorted(rows), float); self.z0, self.z1 = R[0, 0], R[-1, 0]
        self.c = Curve1D(R[:, 0], R[:, 1:])
    def __call__(self, P, cap=True):
        s = self.c(np.clip(P[:, 2], self.z0, self.z1))
        dx, dy = P[:, 0] - s[:, 0], P[:, 1] - s[:, 1]
        a = s[:, 2]; b = np.where(dy > 0, s[:, 3], s[:, 4]); n = s[:, 5]
        q = (np.abs(dx / a) ** n + np.abs(dy / b) ** n + 1e-12) ** (1 / n)
        r = np.hypot(dx, dy); m = np.minimum(a, b)
        d = np.where(r > 1e-4, r * (1 - 1 / q), -m); d = np.where(q < 0.35, (q - 1) * m, d)
        if cap: d = np.maximum(d, np.maximum(P[:, 2] - self.z1, self.z0 - P[:, 2]))
        return d
    def point(self, z, ang):
        """ang 0 = front, 90 = +x"""
        s = self.c(z); th = np.radians(ang); ux, uy = np.sin(th), np.cos(th)
        b = np.where(uy > 0, s[..., 3], s[..., 4]); n = s[..., 5]
        k = (np.abs(ux / s[..., 2]) ** n + np.abs(uy / b) ** n) ** (-1 / n)
        return np.stack([s[..., 0] + ux * k, s[..., 1] + uy * k, np.broadcast_to(z, np.shape(k))], -1)

TORSO = LoftZ([
 # z     cx   cy    a      bf     bb    n
 (90.0,  0, -1.2, 17.2, 10.6, 12.6, 2.25),
 (96.0,  0, -1.0, 16.5, 10.4, 11.6, 2.25),
 (101.0, 0, -0.9, 14.9, 10.0, 9.6, 2.2),
 (106.0, 0, -0.8, 13.2, 9.4, 8.3, 2.2),
 (110.5, 0, -0.7, 12.5, 9.1, 7.9, 2.2),
 (115.0, 0, -0.8, 12.8, 9.4, 8.4, 2.25),
 (120.5, 0, -1.0, 13.7, 10.4, 9.3, 2.3),
 (127.0, 0, -1.3, 14.7, 11.7, 10.0, 2.35),
 (133.0, 0, -1.7, 15.5, 12.5, 10.3, 2.4),
 (138.0, 0, -2.1, 15.7, 11.7, 10.1, 2.4),
 (142.5, 0, -2.5, 14.6, 9.7, 9.3, 2.35),
 (146.5, 0, -2.9, 11.5, 7.6, 7.8, 2.2),
 (150.5, 0, -3.0, 7.4, 6.2, 6.6, 2.0),
 (155.0, 0, -2.6, 5.6, 5.4, 5.8, 2.0),
])

def arm_local(P):
    """coordinates along the straightened left arm: t (cm from the shoulder), front, dorsal"""
    S, E, W = SK.SHOULDER, SK.ELBOW, SK.WRIST
    return S, E, W

def arm_sdf(P, bulk=1.0):
    """bare left arm incl. deltoid, to the wrist"""
    S, E, W = SK.SHOULDER, SK.ELBOW, SK.WRIST
    ua, fa = SK.UARM_DIR, SK.FARM_DIR
    fw = SK.unit(np.array([0, 1.0, 0]) - ua * ua[1]); up = np.cross(ua, fw); up = up if up[2] > 0 else -up
    fw2 = SK.HAND_Y; up2 = SK.HAND_Z
    A = lambda t, f, u: S + ua * t + fw * f + up * u
    B = lambda t, f, u: E + fa * t + fw2 * f + up2 * u
    RU = np.stack([ua, fw, up], 1); RF = np.stack([fa, fw2, up2], 1)
    d = tube(P, [A(-1, 0, 0), A(9, 0, 0), A(20, 0, 0), A(28, 0, 0)], [4.6, 4.35, 3.75, 3.35], 1.0)
    d = smin(d, ellipsoid(P, A(4.6, .1, 1.2), (7.6, 4.9, 4.4), RU), 1.6)                 # deltoid
    d = smin(d, ellipsoid(P, A(15.5, 1.35, .1), (8.4, 2.95, 3.1), RU), 1.2)              # biceps
    d = smin(d, ellipsoid(P, A(14.5, -1.65, .2), (9.0, 2.85, 3.3), RU), 1.2)             # triceps
    d += .16 * seg_gauss(P, A(9.5, 1.0, 4.0), A(21, .4, 3.5), .75)                       # lateral groove
    d = smin(d, sphere(P, E - fw * 1.05, 2.75), 1.0)                                     # olecranon
    f = tube(P, [B(-.5, 0, 0), B(6, .15, 0), B(15, .1, 0), B(FL, 0, 0)], [3.2, 3.45, 2.75, 2.1], 1.2)
    f = smin(f, ellipsoid(P, B(5.2, 1.6, .9), (7.4, 2.3, 2.3), RF), 1.2)                 # brachioradialis
    f = smin(f, ellipsoid(P, B(6.2, -1.45, .2), (7.8, 2.35, 2.5), RF), 1.2)              # flexor / extensor mass
    f = smin(f, ellipsoid(P, B(FL - 1.2, 0, 0), (4.6, 2.72, 1.95), RF), 1.4)             # wrist
    f = smin(f, sphere(P, B(FL - 2.0, -2.05, .75), .95), .8)                             # ulnar head
    return smin(d, f, 1.4)
FL = SK.FARM_LEN

def torso_sdf(P):
    X = P.copy(); X[:, 0] = np.abs(X[:, 0]); S = SK.SHOULDER
    d = TORSO(X)
    d = smin(d, tube(X, [(3.6, -4.4, 156.0), (7.6, -4.6, 150.6), (15.0, -3.2, 147.4)], [2.6, 3.4, 3.2], 1.5), 2.6)     # trapezius
    d = smin(d, capsule(X, (3.0, 2.6, 145.0), (15.0, .8, 147.6), 2.1, 2.4), 3.0)                                        # clavicle / upper chest
    d = smin(d, ellipsoid(X, (11.6, 2.6, 139.5), (5.2, 4.2, 6.2)), 3.0)                                                 # pectoral / front of armpit
    d = smin(d, ellipsoid(X, (11.2, -6.6, 138.0), (5.4, 4.4, 9.0)), 3.0)                                                # scapula / latissimus
    d += .5 * seg_gauss(X, (0, -12.6, 141), (0, -9.5, 108), 1.3)                                                        # spine furrow
    return d

def body_sdf(P):
    """torso with arm blended (left arm shape mirrored)"""
    X = P.copy(); X[:, 0] = np.abs(X[:, 0])
    return smin(torso_sdf(X), arm_sdf(X), 2.6)

# ------------------------------------------------------------------ legs / trousers

def _leg_rows(ease=0.0):
    H_, K, A = SK.HIP, SK.KNEE, SK.ANKLE
    rows = [ # z, a, front, back, n
     (97, 8.0, 8.4, 9.0, 2.1), (92, 8.7, 9.3, 10.0, 2.15), (84, 8.75, 9.4, 9.9, 2.15), (77, 8.25, 8.9, 9.0, 2.1), (69, 7.45, 8.2, 8.1, 2.1), (61, 6.5, 7.3, 6.8, 2.1), (55, 5.75, 6.6, 5.9, 2.15),
     (50.5, 5.45, 6.3, 5.5, 2.2), (46, 5.35, 5.6, 5.9, 2.2), (40, 5.7, 5.3, 6.9, 2.15), (34, 5.5, 5.0, 6.9, 2.1), (28, 4.9, 4.6, 6.0, 2.1), (22, 4.3, 4.3, 4.9, 2.1), (16, 4.0, 4.2, 4.4, 2.1), (10, 4.0, 4.4, 4.4, 2.1), (4, 4.0, 4.4, 4.4, 2.1)]
    out = []
    for z, a, f, b, n in rows:
        if z >= K[2]: t = (H_[2] - z) / (H_[2] - K[2]); c = H_ + (K - H_) * t
        else: t = (K[2] - z) / (K[2] - A[2]); c = K + (A - K) * t
        out.append((z, c[0], c[1] + (0.0 if z > 60 else -.4), a + ease, f + ease, b + ease, n))
    return out
LEG = LoftZ(_leg_rows())

def leg_sdf(P):
    X = P.copy(); X[:, 0] = np.abs(X[:, 0]); return LEG(X)

def pelvis_sdf(P):
    X = P.copy(); X[:, 0] = np.abs(X[:, 0])
    d = LoftZ_PELVIS(X)
    d = smin(d, ellipsoid(X, (8.2, -7.0, 88.5), (8.6, 7.2, 8.6)), 3.0)        # glutes
    d += .35 * seg_gauss(X, (0, -13.5, 95), (0, -12, 82), 1.0)
    return d
LoftZ_PELVIS = LoftZ([
 (82.5, 0, -1.0, 15.0, 7.6, 9.6, 2.2), (87.0, 0, -1.1, 17.0, 9.4, 11.0, 2.25), (92.0, 0, -1.2, 17.4, 10.3, 11.7, 2.3), (97.0, 0, -1.1, 16.4, 10.4, 11.1, 2.25), (102.0, 0, -.9, 14.7, 10.0, 9.6, 2.2), (106.5, 0, -.8, 13.3, 9.5, 8.5, 2.2)])

def fold(P, pts, amp, w):
    """soft cloth ridge along a polyline"""
    return amp * poly_gauss(P, pts, w)

def trouser_sdf(P, folds=True):
    X = P.copy(); sx = np.sign(P[:, 0]); X[:, 0] = np.abs(X[:, 0])
    leg = LEG(X) - (0.45 + 0.50 * smoothstep(74, 58, X[:, 2]) * smoothstep(30, 40, X[:, 2]) + 0.25 * smoothstep(60, 72, X[:, 2]) * smoothstep(90, 78, X[:, 2]))
    leg = leg + 2.5 * smoothstep(90, 97, X[:, 2])
    # keep both legs apart at the inseam
    leg = smax(leg, .45 - X[:, 0], .8)
    d = smin(leg, pelvis_sdf(X) - .45, 2.4)
    if folds:
        q = .33 * fbm(np.stack([X[:, 0] * .22, X[:, 1] * .22, X[:, 2] * .30 + sx * 3.1], 1), 3, seed=11)
        d += q * smoothstep(100, 92, X[:, 2]) * .8
        zz = X[:, 2]
        for z0, a, w, tilt in ((56.0, .30, .9, .16), (45.2, .34, .95, -.14), (41.6, .28, .8, .12), (37.6, .30, .8, -.10), (60.5, .20, 1.0, -.12)):
            back = smoothstep(2.5, -4.5, X[:, 1] - 1.0)
            d -= a * np.exp(-.5 * ((zz - z0 - tilt * (X[:, 0] - 10) * 1.6 - .25 * (X[:, 1])) / w) ** 2) * (.25 + .75 * back)
        for k in range(3):
            d -= fold(X, [(2.5 + k * .4, 8.5 - k * .6, 86.5 - 2.2 * k), (8.0, 9.6, 88.6 - 1.4 * k), (14.5, 6.0, 91.5 - 1.0 * k)], .24, .7)
    return d

# ------------------------------------------------------------------ boots
def foot_frame():
    y = np.radians(SK.FOOT_YAW); return np.array([[np.cos(y), np.sin(y), 0], [-np.sin(y), np.cos(y), 0], [0, 0, 1]]).T
def boot_sdf(P, sole=False):
    X = P.copy(); X[:, 0] = np.abs(X[:, 0])
    A = SK.ANKLE; shaft = LEG(X) - (.72 + .30 * smoothstep(22, 32, X[:, 2]))
    shaft = np.maximum(shaft, 6.0 - X[:, 2])
    q = X - np.array([A[0], 0, 0]); y = np.radians(SK.FOOT_YAW)
    L = np.stack([q[:, 0] * np.cos(y) - q[:, 1] * np.sin(y), q[:, 0] * np.sin(y) + q[:, 1] * np.cos(y), q[:, 2]], 1)
    # L: lateral (+ = outside), forward, up
    d = ellipsoid(L, (.1, -2.5, 6.6), (4.15, 5.4, 6.2))                                     # heel
    d = smin(d, tube(L, [(.2, -1.0, 12.0), (.2, 4.4, 8.4), (.25, 10.2, 5.7), (.3, 14.8, 4.9)], [4.3, 4.1, 3.6, 3.15], 1.2), 2.0)      # instep
    d = smin(d, ellipsoid(L, (.35, 13.0, 4.0), (5.0, 7.4, 3.6)), 1.8)                       # toe box
    d = smin(d, box(L, (.2, 4.6, 4.2), (4.0, 13.4, 1.7), 1.6), 1.6)
    d = smin(d, shaft, 2.2)
    return np.maximum(d, 2.4 - X[:, 2])

def sole_outline(n=48):
    """closed footprint polyline in the foot frame (lateral, forward)"""
    p = [(.3, 21.4), (2.7, 20.6), (4.7, 17.6), (5.5, 13.0), (5.2, 8.0), (4.75, 3.0), (4.75, -2.0), (4.45, -5.9), (2.6, -8.5), (0, -9.1), (-2.6, -8.5), (-4.4, -5.9), (-4.6, -2.0), (-4.0, 3.0), (-4.05, 8.0), (-4.55, 13.0), (-4.1, 17.6), (-2.1, 20.6)]
    return catmull(np.array(p, float), n, closed=True)

def foot_to_world(L, side=1):
    y = np.radians(SK.FOOT_YAW); L = np.asarray(L, float)
    x = L[..., 0] * np.cos(y) + L[..., 1] * np.sin(y); yy = -L[..., 0] * np.sin(y) + L[..., 1] * np.cos(y)
    return np.stack([side * (x + SK.ANKLE[0]), yy, L[..., 2]], -1)

def full_preview(P):
    d = np.minimum(body_sdf(P), trouser_sdf(P)); return np.minimum(d, boot_sdf(P))
