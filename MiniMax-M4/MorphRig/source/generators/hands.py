"""Left hand: organic, bare skin, five articulated fingers.

The palm is a 34-vertex tube; four fingers start from the knuckle ring (each
finger owns 3 dorsal + 3 palmar vertices plus two web vertices) and the thumb
starts from a hole in the radial side of the palm.  Web quads close the gaps
between neighbouring fingers.
"""
import math
import numpy as np
import skeleton_def as S
from meshlib import (loft, frame_ring, norm, lerp, smoothstep, blend_w, add_w, normalize_weights)
import uvatlas as A

NPALM = 34
NFINGER = 8
FINGER_R = {"thumb": 0.0118, "index": 0.0092, "middle": 0.0096, "ring": 0.0090, "pinky": 0.0080}

# distance along the hand, half width (x), half thickness (z), x centre
PALM = [
    (-0.032, 0.0235, 0.0165, 0.002),
    (0.000, 0.0270, 0.0190, 0.002),
    (0.022, 0.0320, 0.0186, 0.003),
    (0.045, 0.0378, 0.0174, 0.004),
    (0.068, 0.0414, 0.0158, 0.004),
    (0.088, 0.0422, 0.0142, 0.004),
    (0.096, 0.0422, 0.0136, 0.004),
]


def palm_phi():
    """angular position (deg) of the 34 palm ring vertices; 0 = thumb side, 90 = back of hand"""
    ph = [0.0]
    for i in range(15):
        ph.append(12.0 + 156.0 * i / 14.0)
    ph.append(180.0)
    for i in range(15):
        ph.append(348.0 - 156.0 * i / 14.0)
    return ph


def palm_ring(side, s, w, t, xc):
    ph = palm_phi()
    pts = []
    # the thenar eminence: the muscle pad the thumb grows out of
    thenar = 0.0105 * math.exp(-((s - 0.026) / 0.034) ** 2)
    for a in ph:
        r = math.radians(a)
        c, sn = math.cos(r), math.sin(r)
        e = 2.0 / 2.5
        px = xc + w * math.copysign(abs(c) ** e, c)
        pz = t * math.copysign(abs(sn) ** e, sn)
        if c > 0.0:
            px += thenar * (c ** 1.4)
        if sn < 0.0:
            pz -= thenar * 0.62 * ((-sn) ** 1.2)
        pts.append(S.hand_point((px, s, pz), side))
    return pts


def finger_weights(name, side, s, L):
    """s = distance from the finger base along the finger; L = phalanx lengths"""
    f1, f2, f3 = f"{name}_01_{side}", f"{name}_02_{side}", f"{name}_03_{side}"
    h = f"hand_{side}"
    L1, L2, L3 = L
    if s <= L1:
        t = s / L1
        if t < 0.14:
            return {h: 0.55, f1: 0.45}
        if t < 0.36:
            return {h: 0.15, f1: 0.85}
        if t < 0.85:
            return {f1: 1.0}
        k = (t - 0.85) / 0.15
        return {f1: 1.0 - 0.5 * k, f2: 0.5 * k}
    if s <= L1 + L2:
        t = (s - L1) / L2
        if t < 0.12:
            k = t / 0.12
            return {f1: 0.5 - 0.35 * k, f2: 0.5 + 0.35 * k}
        if t < 0.85:
            return {f2: 1.0}
        k = (t - 0.85) / 0.15
        return {f2: 1.0 - 0.5 * k, f3: 0.5 * k}
    t = (s - L1 - L2) / L3
    if t < 0.12:
        k = t / 0.12
        return {f2: 0.5 - 0.35 * k, f3: 0.5 + 0.35 * k}
    return {f3: 1.0}


def finger_rings(name, side, base_loop, detail=1.0):
    """rings (excluding the base loop) for one finger, plus their weights"""
    pts = [np.array(p) for p in S.finger_chain(name, side)]
    L = S.FINGERS[name][2]
    L1, L2, L3 = L
    r0 = FINGER_R[name]
    HX = np.array(S.HAND_X) if side == "l" else np.array(S.mirror(S.HAND_X))
    HZ = np.array(S.HAND_Z) if side == "l" else np.array(S.mirror(S.HAND_Z))
    marks = [
        (0.10 * L1, 1.02), (0.35 * L1, 0.98), (0.62 * L1, 0.96), (0.85 * L1, 0.95),
        (1.00 * L1, 0.95), (L1 + 0.10 * L2, 0.95), (L1 + 0.50 * L2, 0.92),
        (L1 + 0.85 * L2, 0.88), (L1 + L2, 0.87), (L1 + L2 + 0.10 * L3, 0.86),
        (L1 + L2 + 0.55 * L3, 0.82), (L1 + L2 + 0.86 * L3, 0.74),
        (L1 + L2 + 0.96 * L3, 0.56), (L1 + L2 + 0.995 * L3, 0.26),
    ]
    if detail < 0.75:
        keep = [1, 3, 4, 5, 7, 8, 9, 11, 12]
        if detail < 0.4:
            keep = [1, 4, 5, 9, 12]
        marks = [marks[i] for i in keep]
    rings, wts = [], []
    for s, rr in marks:
        if s <= L1:
            d = norm(pts[1] - pts[0]); p = pts[0] + d * s
        elif s <= L1 + L2:
            d = norm(pts[2] - pts[1]); p = pts[1] + d * (s - L1)
        else:
            d = norm(pts[3] - pts[2]); p = pts[2] + d * (s - L1 - L2)
        rad = norm(HX - d * float(np.dot(HX, d)))
        dor = norm(np.cross(d, rad))
        if float(np.dot(dor, HZ)) < 0:
            dor = -dor
        rw = r0 * rr
        rt = r0 * rr * (0.92 if name != "thumb" else 0.95)
        if s < 0.2 * L1:
            rt *= 1.25
        if name == "thumb":
            # the thumb curls towards the palm instead of running straight
            curl = 0.16 * (s / (L1 + L2 + L3)) ** 1.6
            p = p - dor * curl * (L1 + L2 + L3)
        rings.append(frame_ring(p, rad, dor, NFINGER, rw, rt, 2.0, 0.0))
        wts.append([finger_weights(name, side, s, L) for _ in range(NFINGER)])
    return rings, wts, marks


def finger_paints(name, side, marks, L):
    """per vertex paint channels: the fingernail on the dorsal finger tip"""
    total = L[0] + L[1] + L[2]
    out = []
    for mk in marks:
        s = mk[0]
        tip = smoothstep(0.72 * total, 0.93 * total, s)
        row = []
        for k in range(NFINGER):
            psi = 2.0 * math.pi * k / NFINGER
            dorsal = max(0.0, math.sin(psi))
            row.append({"nail": tip * smoothstep(0.15, 0.75, dorsal)})
        out.append(row)
    return out


def build_left_hand(geo, detail=1.0):
    side = "l"
    isl = geo.island("hand_l", "Skin", "Skin", A.rect("Skin", "hand_l"))
    isl.paint = "hand"
    rows = PALM if detail >= 0.75 else [PALM[i] for i in (0, 1, 3, 5, 6)]
    if detail < 0.4:
        rows = [PALM[i] for i in (0, 2, 4, 6)]
    rings = [palm_ring(side, s, w, t, xc) for (s, w, t, xc) in rows]
    ph = palm_phi()
    col = {round(a, 3): i for i, a in enumerate(ph)}
    c_p0, c_sr, c_d0 = col[348.0], col[0.0], col[12.0]
    # thumb hole: rings 1..3 (or 1..2 at low detail), columns p0 / side_r / d0
    r0, r1 = (1, 3) if detail >= 0.75 else (1, 2)
    skip = set()
    for i in range(r0, r1):
        skip.add((i, c_p0))
        skip.add((i, c_sr))

    def w_palm(i, j, p):
        if i == 0:
            return {"hand_l": 0.7, "lowerarm_twist_02_l": 0.3}
        return {"hand_l": 1.0}

    idx = loft(isl, rings, weights=w_palm, flip=True, skip=skip,
               param_u=ph + [360.0], param_v=[r[0] for r in rows])
    last = len(rows) - 1
    knuckle = idx[last]
    d_idx = [knuckle[col[round(12.0 + 156.0 * i / 14.0, 3)]] for i in range(15)]
    p_idx = [knuckle[col[round(348.0 - 156.0 * i / 14.0, 3)]] for i in range(15)]
    side_r = knuckle[c_sr]
    side_u = knuckle[col[180.0]]

    # web quads between neighbouring fingers
    for i in range(3):
        a, b = d_idx[3 * i + 3], d_idx[3 * i + 4]
        c, d = p_idx[3 * i + 3], p_idx[3 * i + 2]
        uv = isl.uv(0.5, 0.98)
        isl.face((a, d, c, b), (uv, uv, uv, uv))

    loops = [
        [side_r, d_idx[0], d_idx[1], d_idx[2], d_idx[3], p_idx[2], p_idx[1], p_idx[0]],
        [p_idx[3], d_idx[4], d_idx[5], d_idx[6], d_idx[7], p_idx[6], p_idx[5], p_idx[4]],
        [p_idx[7], d_idx[8], d_idx[9], d_idx[10], d_idx[11], p_idx[10], p_idx[9], p_idx[8]],
        [p_idx[11], d_idx[12], d_idx[13], d_idx[14], side_u, p_idx[14], p_idx[13], p_idx[12]],
    ]
    for name, loop in zip(("index", "middle", "ring", "pinky"), loops):
        base = [geo.verts[i] for i in loop]
        frings, fwts, marks = finger_rings(name, side, base, detail)
        allr = [base] + frings
        allw = [[{"hand_l": 1.0} for _ in range(NFINGER)]] + fwts
        allp = [[{} for _ in range(NFINGER)]] + finger_paints(name, side, marks, S.FINGERS[name][2])
        loft(isl, allr, weights=allw, paints=allp, flip=True, ring0_idx=loop, cap_end="fan",
             uv_t=[0.0] + [0.05 + 0.9 * (i + 1) / len(frings) for i in range(len(frings))],
             param_v=[0.0] + [m[0] for m in marks])

    # thumb from the hole in the palm
    if detail >= 0.75:
        tloop = [idx[1][c_p0], idx[1][c_sr], idx[1][c_d0], idx[2][c_d0], idx[3][c_d0],
                 idx[3][c_sr], idx[3][c_p0], idx[2][c_p0]]
    else:
        tloop = [idx[1][c_p0], idx[1][c_sr], idx[1][c_d0], idx[2][c_d0],
                 idx[2][c_sr], idx[2][c_p0]]
    base = [geo.verts[i] for i in tloop]
    frings, fwts, marks = finger_rings("thumb", side, base, detail)
    # match the ring phase to the hole: rotate the generated rings so that
    # they line up with the boundary of the hole in the palm
    n = len(tloop)
    keep = tuple(range(NFINGER)) if n >= NFINGER else (0, 1, 3, 4, 5, 7)
    cands = []
    for rev in (False, True):
        for bj_ in range(NFINGER):
            e = 0.0
            for j in range(len(keep)):
                k = (keep[j] + bj_) % NFINGER
                if rev:
                    k = (NFINGER - 1 - k) % NFINGER
                e += float(np.linalg.norm(np.array(frings[0][k]) - np.array(base[j])))
            cands.append((e, rev, bj_))
    cands.sort(key=lambda t: t[0])
    _, rev, bj = cands[0]
    if rev:
        frings = [[r[NFINGER - 1 - i] for i in range(NFINGER)] for r in frings]
        fwts = [[w[NFINGER - 1 - i] for i in range(NFINGER)] for w in fwts]
    frings = [r[bj:] + r[:bj] for r in frings]
    if len(keep) != NFINGER:
        # low detail: drop two ring vertices to match the smaller hole
        frings = [[r[k] for k in keep] for r in frings]
        fwts = [[w[k] for k in keep] for w in fwts]
    allr = [base] + frings
    allw = [[{"hand_l": 1.0} for _ in range(n)]] + fwts
    allp = [[{} for _ in range(n)]] + finger_paints("thumb", side, marks, S.FINGERS["thumb"][2])
    loft(isl, allr, weights=allw, paints=allp, flip=True, ring0_idx=tloop, cap_end="fan",
         uv_t=[0.0] + [0.05 + 0.9 * (i + 1) / len(frings) for i in range(len(frings))],
         param_v=[0.0] + [m[0] for m in marks])
    return geo


def build_hands(geo, detail=1.0):
    build_left_hand(geo, detail)
    return geo
