"""MORPHRIG - analytic skin weights.  All inputs in body sculpt space (cm).

Weights are computed on the coarse cages and carried through Catmull-Clark (linear), so LOD0/1/2 agree.
A weight set is a dict bone -> (n,) array; `pack` turns it into a normalised (n, nbones) matrix (max 8 influences).
"""
import numpy as np
from mr_sdf import smoothstep
import mr_skeleton as SK, mr_head_sculpt as HS
from mr_topo import lap_matrix, smooth

BN = SK.ORDER; BI = {b: i for i, b in enumerate(BN)}; NB = len(BN)

def pack(d, n, maxinf=8):
    W = np.zeros((n, NB))
    for b, w in d.items(): W[:, BI[b]] += np.broadcast_to(w, (n,))
    return limit(W, maxinf)

def limit(W, maxinf=8):
    W = np.clip(W, 0, None); W[W < .004] = 0
    if maxinf < W.shape[1]:
        k = np.argsort(-W, axis=1)[:, maxinf:]; np.put_along_axis(W, k, 0, axis=1)
    return W / np.maximum(W.sum(1, keepdims=True), 1e-9)

def add(d, b, w): d[b] = d.get(b, 0) + w

def chain(t, joints, widths):
    c = [np.ones_like(t)] + [smoothstep(j - w, j + w, t) for j, w in zip(joints, widths)] + [np.zeros_like(t)]
    return [c[i] - c[i + 1] for i in range(len(joints) + 1)]

SPINE = ['pelvis', 'spine_01', 'spine_02', 'spine_03', 'spine_04', 'neck_01']
SPINE_Z = [104.0, 113.0, 122.5, 133.0, 149.5]; SPINE_W = [5.0, 5.5, 6.0, 7.0, 3.5]

def spine(P, scale, d):
    for b, w in zip(SPINE, chain(P[:, 2] + .06 * P[:, 1], SPINE_Z, SPINE_W)): add(d, b, w * scale)

def side_split(P): return (P[:, 0] >= 0)

def tri(c, k=.90):
    """split a joint blend c (0 parent .. 1 child) into parent / half-rotation helper / child; the helper keeps the ring radius"""
    h = k * np.clip(4 * c * (1 - c), 0, 1) ** .75; return (1 - c) * (1 - h), h, c * (1 - h)

def shoulder_fields(X):
    """X: points mirrored to the left side. returns (shoulder blend 0 body .. 1 arm, clavicle field, along-arm coordinate, dorsal coordinate)"""
    r = X - SK.SHOULDER; a = r @ SK.UARM_DIR; up = r @ np.array([.669, 0, .743])
    ctr = np.where(up > 0, .2 + .06 * up, .2 + .42 * np.minimum(-up, 7)); wid = 5.2 + .12 * np.abs(up)
    u = smoothstep(ctr - wid, ctr + wid, a) * np.maximum(smoothstep(122, 134, X[:, 2]), smoothstep(5, 9, a))
    c = smoothstep(2.5, 13.0, X[:, 0]) * smoothstep(130, 145, X[:, 2])
    return u, c, a, up

def upperarm_twist(a, total, d, s):
    t1 = 1 - smoothstep(3.0, 13.0, a); t3 = smoothstep(13.0, 23.0, a); t2 = 1 - t1 - t3
    add(d, 'upperarm_twist_01' + s, total * t1); add(d, 'upperarm_twist_02' + s, total * t2); add(d, 'upperarm' + s, total * t3)

def torso(P, sleeve=None):
    """vest / undersuit shell. sleeve: bool mask of vertices that belong to the sleeve (full arm binding)"""
    d = {}; n = len(P); X = P.copy(); X[:, 0] = np.abs(X[:, 0]); L = side_split(P); sl = np.zeros(n, bool) if sleeve is None else sleeve
    u, c, a, up = shoulder_fields(X); vest = .42 * smoothstep(-4.5, 1.5, a) * smoothstep(-7.5, .5, up) * smoothstep(130, 139, X[:, 2])
    wp, wh, wc = tri(u); wh = np.where(sl, wh, vest); wc = np.where(sl, wc, 0); cl = np.where(sl, .85, .72 * c) * (1 - wh - wc)
    spine(P, 1 - wh - wc - cl, d)
    for s, m in (('_l', L), ('_r', ~L)):
        add(d, 'clavicle' + s, cl * m); add(d, 'shoulder_corr' + s, wh * m); upperarm_twist(a, wc * m, d, s)
    return d

def arm(P, hand_tag=None):
    """left skin arm + hand. hand_tag: dict finger -> vertex ids ; other verts are arm / palm"""
    d = {}; n = len(P); u, c, a, up = shoulder_fields(P); pS, hS, u = tri(u)
    E, W_ = SK.ELBOW, SK.WRIST; ax = SK.unit(SK.UARM_DIR + SK.FARM_DIR); fw = SK.unit(np.array([0, 1.0, 0]) - ax * ax[1])
    r = P - E; e = r @ ax; f = r @ fw; ce = smoothstep(-3.0 - .28 * np.maximum(-f, 0), 3.0 - .45 * np.maximum(-f, 0), e)
    h = (P - W_) @ SK.HAND_X; ch = smoothstep(-1.9, 1.9, h)
    spine(P, pS * .25, d); add(d, 'clavicle_l', pS * .75); add(d, 'shoulder_corr_l', hS); pE, hE, cE = tri(ce); full = (a > 12); u = np.where(full, 1.0, u)
    upperarm_twist(a, u * pE, d, '_l'); add(d, 'elbow_corr_l', u * hE)
    fa = r @ SK.FARM_DIR; low = u * cE * (1 - ch); k1 = smoothstep(5, 13, fa); k2 = smoothstep(13, 21, fa)
    add(d, 'lowerarm_l', low * (1 - k1)); add(d, 'lowerarm_twist_01_l', low * (k1 - k2)); add(d, 'lowerarm_twist_02_l', low * k2)
    hw = u * cE * ch
    FN = ('thumb', 'index', 'middle', 'ring', 'pinky'); cf = {}
    for k, nme in enumerate(FN):
        q = SK.finger_points(nme); m = np.zeros(n, bool)
        if hand_tag: m[hand_tag[nme]] = True
        ax0 = SK.unit(q[1] - q[0]); s0 = (P - q[0]) @ ax0; lat = np.linalg.norm(P - q[0] - s0[:, None] * ax0, axis=1)
        if nme == 'thumb': g = np.where(m, smoothstep(-1.6, 1.6, s0), smoothstep(-1.4, 1.8, s0) * smoothstep(2.9, 1.2, lat) * .9)
        else: g = np.where(m, smoothstep(-1.1, 1.1, s0), smoothstep(-1.2, 1.4, s0) * smoothstep(1.75, .75, lat))
        cf[nme] = (g, m, q)
    tot = sum(g * ~m for g, m, q in cf.values()); sc = np.where(tot > 1, 1 / np.maximum(tot, 1e-6), 1)
    hand_left = np.ones(n)
    for nme, (g, m, q) in cf.items():
        g = np.where(m, g, g * sc)
        for o, (g2, m2, _) in cf.items():
            if o != nme: g = np.where(m2, 0, g)
        seg = [q[1] - q[0], q[2] - q[1], q[3] - q[2]]; b1 = SK.unit(SK.unit(seg[0]) + SK.unit(seg[1])); b2 = SK.unit(SK.unit(seg[1]) + SK.unit(seg[2])); r1 = (.62 if nme != 'thumb' else .85)
        k1 = smoothstep(-r1, r1, (P - q[1]) @ b1) * m; k2 = smoothstep(-r1 * .85, r1 * .85, (P - q[2]) @ b2) * m
        add(d, nme + '_01_l', hw * g * (1 - k1)); add(d, nme + '_02_l', hw * g * (k1 - k2)); add(d, nme + '_03_l', hw * g * k2); hand_left -= g
    add(d, 'hand_l', hw * np.clip(hand_left, 0, 1)); return d

def leg(P):
    """trousers"""
    d = {}; X = P.copy(); X[:, 0] = np.abs(X[:, 0]); L = side_split(P); x, y, z = X.T
    fr = smoothstep(-4.0, 5.5, y); zf = np.clip(82.5 + 1.02 * (x - 1.5), 82, 96.5); zb = 87.0 + .22 * np.clip(x - 3, 0, 12); zc = zb + (zf - zb) * fr; w = 9.5 - 3.6 * fr
    th = smoothstep(zc + w, zc - w, z); th *= smoothstep(-.5, 2.6, x) * .5 + .5                                       # centre seam: half
    kn = smoothstep(5.6, -5.6, z - SK.KNEE[2] + .06 * (y - SK.KNEE[1])); pH, hH, cH = tri(th, .80); pK, hK, cK = tri(kn, .92); below = z < 72; cH = np.where(below, 1.0, cH); hH = np.where(below, 0, hH); pH = np.where(below, 0, pH); K = cH * cK; T = cH * pK; KH = cH * hK; s = SK.HIP[2] - z
    t1 = 1 - smoothstep(4, 24, s); c2 = smoothstep(36, 22, z); pel = pH
    cen = smoothstep(2.6, 0, x) * .5                                                                               # share of the other leg near the centre line
    for sfx, m, o in (('_l', L, ~L), ('_r', ~L, L)):
        k = m * (1 - cen) + o * cen
        add(d, 'thigh_twist_01' + sfx, T * t1 * k); add(d, 'thigh' + sfx, T * (1 - t1) * k); add(d, 'calf' + sfx, K * (1 - c2) * k); add(d, 'calf_twist_01' + sfx, K * c2 * k); add(d, 'hip_corr' + sfx, hH * k); add(d, 'knee_corr' + sfx, KH * k)
    zz = P[:, 2] + .06 * P[:, 1]; c = smoothstep(99, 109, zz); add(d, 'pelvis', pel * (1 - c * .35)); add(d, 'spine_01', pel * c * .35); return d

def boot(P):
    """left boot / sole"""
    d = {}; r = P - SK.ANKLE; y = np.radians(SK.FOOT_YAW); fwd = np.array([np.sin(y), np.cos(y), 0]); f = r @ fwd
    ft = smoothstep(-2.6, 3.4, (3.6 - r[:, 2]) + .55 * np.clip(f, -4, 8)); bl = smoothstep(-2.0, 2.2, (P - SK.BALL) @ fwd)
    tw = smoothstep(34, 20, P[:, 2]); add(d, 'calf_l', (1 - ft) * (1 - tw)); add(d, 'calf_twist_01_l', (1 - ft) * tw); add(d, 'foot_l', ft * (1 - bl)); add(d, 'ball_l', ft * bl); return d

def solve_laplace(n, faces, fixed_idx, fixed_val, it=1500, init=None):
    ev, deg = lap_matrix(faces, n); v = np.zeros(n) if init is None else init.copy(); v[fixed_idx] = fixed_val; free = np.ones(n); free[fixed_idx] = 0
    return smooth(v, ev, deg, .92, it, free)

def head(P, faces, tags):
    """head cage (full, both sides). P in body space"""
    d = {}; H = P - SK.HEAD_ORIGIN; n = len(P); X = H.copy(); X[:, 0] = np.abs(X[:, 0]); x, y, z = X.T
    # jaw field: harmonic interpolation between anatomical constraints
    fix = {}; 
    def setv(m, v): fix.update({int(i): v for i in np.where(m)[0]})
    setv(z > -4.7, 0.0); setv((z < -12.6), 0.0)
    line = -2.6 + (-7.4 + 2.6) * (y + 6.6) / (0.9 + 6.6)                                   # TMJ -> mouth corner line
    setv((y < -7.0), 0.0); setv((z > line + 3.0) & (y > -7.0) & (y < .6), 0.0)
    setv((z < -8.7) & (z > -11.9) & (y > -2.6) & (HS.BASE(H) < 1.2), 1.0)
    setv((z < line - 3.0) & (z > -11) & (y > -5.0) & (HS.BASE(H) < .8), 1.0)
    for s in ('_l', '_r'):
        for k in range(3, 11):
            ids = tags['lip%d' % k + s]; 
            for j, i in enumerate(ids): fix[int(i)] = 0.0 if j < 6 else (1.0 if j > 10 else [.12, .30, .48, .68, .88][j - 6])
    jaw = solve_laplace(n, faces, np.array(list(fix)), np.array(list(fix.values())))
    hd = smoothstep(4.6, .4, HS.BASE(H)); hd = np.where(z > -8.0, np.maximum(hd, smoothstep(-13, -8, z)), hd); hd[H[:, 2] > -4] = 1; hd = np.maximum(hd, jaw)
    for k in ('nostril', 'ear', 'eye', 'lip'):
        for t, ids in tags.items():
            if t.startswith(k): hd[ids] = 1
    nk = 1 - hd; zz = P[:, 2] - .25 * (P[:, 1] + 2); c2 = smoothstep(149.5, 157.5, zz); cs = smoothstep(152.0, 146.5, zz) * .75
    add(d, 'head', hd * (1 - jaw)); add(d, 'jaw', hd * jaw); add(d, 'spine_04', nk * cs); add(d, 'neck_01', nk * (1 - cs) * (1 - c2)); add(d, 'neck_02', nk * (1 - cs) * c2); return d, jaw

def along(P, chain_pts, names, w=1.0):
    """weights along a bone chain (nearest arc-length)"""
    c = np.asarray(chain_pts, float); seg = np.diff(c, axis=0); L = np.linalg.norm(seg, axis=1); cum = np.concatenate([[0], np.cumsum(L)]); best = np.full(len(P), 1e9); s = np.zeros(len(P))
    for i in range(len(seg)):
        t = np.clip((P - c[i]) @ seg[i] / L[i] ** 2, 0, 1); dd = np.linalg.norm(P - c[i] - t[:, None] * seg[i], axis=1); m = dd < best; best[m] = dd[m]; s[m] = cum[i] + t[m] * L[i]
    return {b: k for b, k in zip(names, chain(s, cum[1:-1], [w * 1.6] * (len(names) - 1)))}

def nearest(P, Q, WQ, k=4):
    """copy weights from the k nearest vertices of a reference surface"""
    out = np.zeros((len(P), WQ.shape[1]))
    for i in range(0, len(P), 400):
        D = np.linalg.norm(P[i:i + 400, None] - Q[None], axis=2); idx = np.argpartition(D, k, axis=1)[:, :k]; dd = np.take_along_axis(D, idx, 1); w = 1 / np.maximum(dd, .05) ** 2; w /= w.sum(1, keepdims=True); out[i:i + 400] = (WQ[idx] * w[..., None]).sum(1)
    return out

def mirror_matrix(W):
    """swap _l / _r columns"""
    p = [BI[b[:-2] + '_r'] if b.endswith('_l') else (BI[b[:-2] + '_l'] if b.endswith('_r') and b[:-2] + '_l' in BI else BI[b]) for b in BN]; return W[:, p]
