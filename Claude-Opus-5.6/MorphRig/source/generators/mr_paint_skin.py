"""MORPHRIG step 2b: skin set (head, ears, neck, left arm + hand, mouth)."""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from mr_tex import *
from mr_tex import vn
import mr_tex as T, mr_head_sculpt as HS, mr_body_sculpt as BS, mr_skeleton as SK, mr_extras as EX
from mr_sdf import project, gauss, catmull, Curve1D
F = np.float32

def brow_strokes(rng, n=230):
    """hair strokes of the left brow in head-local x,z (y from the surface): list of (x0,z0,x1,z1,w)"""
    lo = Curve1D([1.15, 2.2, 3.4, 4.4, 5.55], [1.72, 1.98, 2.28, 2.30, 1.72]); th = Curve1D([1.15, 1.7, 2.8, 4.0, 5.0, 5.55], [.52, .66, .60, .44, .25, .08]); out = []
    for k in range(n):
        x = 1.12 + 4.35 * rng.beta(1.05, 1.15); v = rng.uniform(0, 1); z = lo(x) + th(x) * v; a = np.interp(x, [1.1, 1.7, 2.6, 4.2, 5.5], [82, 62, 34, 6, -28]) + rng.normal(0, 8) - 22 * v * (x > 1.8); L = np.interp(x, [1.1, 2, 4, 5.5], [.42, .52, .50, .36]) * rng.uniform(.75, 1.2); a = np.radians(a); out.append((x, z, x + L * np.cos(a), z + L * np.sin(a), rng.uniform(.012, .022)))
    return np.array(out)

def paint(cache, out, res, seed=5):
    t0 = time.time(); a = T.load(cache, 'skin', res); P = a.P; H = P - SK.HEAD_ORIGIN.astype(F); X = H.copy(); X[:, 0] = np.abs(X[:, 0]); x, y, z = X.T; rng = np.random.default_rng(seed); g = lambda c, s: gauss(X, c, s).astype(F)
    lipc, eyec = a.A[:, 0], a.A[:, 1]; head = a.inpart('head'); face = a.region('face', 'eyelid', 'lips', 'nostril', 'ear', 'neck', 'scalp'); arm = a.region('arm', 'hand', 'finger'); skin = face | arm
    n1 = noise(P, .35, 3, 1); n2 = noise(P, 1.6, 4, 2); n3 = noise(P, 6.0, 3, 3)
    # -------------------------------------------------------------- base tone
    base = np.array([.665, .468, .365], F); col = np.repeat(base[None], a.n, 0); red = .10 * n1 + .10 * n2; mel = .30 * n1 + .22 * n2 + .20 * n3
    red += head * (.62 * g((4.0, .4, -3.0), (1.9, 2.2, 1.5)) + .50 * g((0, 2.9, -3.7), (1.1, 1.3, .8)) + .35 * g((1.5, 1.7, -4.2), (.6, 1, .6)) + .22 * g((0, 1.3, -10.2), (1.5, 1.5, 1.0)) - .30 * g((0, 1.4, 5.0), (4, 3, 2.2))) + .75 * a.region('ear') * (.5 + .5 * smoothstep(-.5, .5, n2 + .3)) 
    mel += head * (.55 * g((3.1, 1.0, -1.30), (1.3, 1.2, .36)) + .35 * g((1.7, 1.1, -.4), (.4, 1, .8)) - .25 * g((4.2, .2, -1.9), (1.4, 1.8, .6)) - .22 * g((0, 2.6, -2.0), (.4, 1.5, 1.6)) + .35 * g((0, -4, -11.6), (5, 5, 1.6)))
    # hand
    L = ((P - SK.WRIST) @ np.stack([SK.HAND_X, SK.HAND_Y, SK.HAND_Z], 1)).astype(F) / SK.HAND_S; dors = a.N @ SK.HAND_Z.astype(F); hand = a.region('hand', 'finger'); joints = np.zeros(a.n, F); crease = np.zeros(a.n, F); nail = np.zeros(a.n, F); nedge = np.zeros(a.n, F); tips = np.zeros(a.n, F)
    for f in ('thumb', 'index', 'middle', 'ring', 'pinky'):
        q = SK.finger_points(f); r = np.array(SK.THUMB['r'] if f == 'thumb' else SK.FINGERS[f]['r']) * SK.HAND_S; hz = SK.HAND_Z if f != 'thumb' else SK.unit(SK.HAND_Z * .62 + SK.HAND_Y * .30 - SK.HAND_X * .45)
        for j in ((1, 2) if f != 'thumb' else (1, 2)):
            ax = SK.unit(q[j + 1] - q[j - 1]) if j < 3 else 0; s = (P - q[j]) @ ax; d = np.linalg.norm(P - q[j] - s[:, None] * ax, axis=1); near = (np.abs(s) < 1.0) & (d < r[j] * 1.7) & hand; joints[near] += np.exp(-.5 * (s[near] / .42) ** 2)
            up = (a.N[near] @ hz); w = np.where(up > 0, 1.0, .9)
            for o, k in ((-.26, .55), (-.09, 1), (.08, 1), (.25, .6)): crease[near] = np.maximum(crease[near], k * w * np.exp(-.5 * ((s[near] - o + .05 * np.sin(d[near] * 9)) / .022) ** 2))
        ax = SK.unit(q[3] - q[2]); z_ = SK.unit(hz - ax * (hz @ ax)); y_ = np.cross(z_, ax); c = q[3] - ax * r[3] * .92 + z_ * r[3] * .7; v = P - c; al, ac, dn = v @ ax, v @ y_, a.N @ z_.astype(F); wA, wB = r[3] * .98, r[3] * .80; e = np.abs(al / wA) ** 2.6 + np.abs(ac / wB) ** 2.4; ok = hand & (np.linalg.norm(v, axis=1) < 1.8) & (dn > .05)
        nail = np.where(ok, np.maximum(nail, 1 - smoothstep(.86, 1.0, e)), nail); nedge = np.where(ok, np.maximum(nedge, np.exp(-.5 * ((e - 1.02) / .12) ** 2)), nedge); tips = np.maximum(tips, (np.exp(-.5 * (np.linalg.norm(P - q[3], axis=1) / 1.1) ** 2) * hand).astype(F))
    palm = smoothstep(.05, -.55, dors) * hand; red += .55 * joints * (dors > 0) + .55 * tips + .45 * palm; mel += .45 * joints * (dors > 0) - .9 * palm
    el = np.linalg.norm(P - (SK.ELBOW + np.array([0, -3.2, 0])), axis=1); red += arm * .45 * np.exp(-.5 * (el / 2.2) ** 2); mel += arm * .55 * np.exp(-.5 * (el / 2.0) ** 2); mel += arm * .25 * smoothstep(-.2, .8, a.N[:, 2])
    col *= (1 - .105 * mel)[:, None]; col += red[:, None] * np.array([.045, -.040, -.030], F)
    # freckles
    fz = head & (z < 1.5) & (z > -6) & (y > -2.5); d1, _ = cells(P, 3.1, 7, fz); fk = (1 - smoothstep(.10, .24, d1)) * smoothstep(-.05, .5, vn(P, 2.0, 21)) * head * np.clip(1.2 * g((2.4, 1.4, -2.2), (2.2, 2.0, 1.3)) + .5 * g((0, 2.3, -1.6), (1.2, 2, 1.4)), 0, 1); d1, _ = cells(P, 1.7, 9, skin); fk2 = (1 - smoothstep(.06, .16, d1)) * smoothstep(.25, .6, vn(P, .8, 23)) * (arm | head) * .7
    col = mix(col, col * np.array([.72, .60, .52], F), np.clip(fk + fk2, 0, 1) * .65)
    a.rough[:] = .50 + .05 * n2 + .03 * n3; a.rough -= head * (.10 * g((0, 2.4, -2.6), (1.0, 1.6, 1.8)) + .07 * g((0, 1.4, 4.8), (3.0, 2, 1.8)) + .05 * g((0, 1.4, -10.2), (1.2, 1.2, .8))); a.rough += .05 * palm
    # -------------------------------------------------------------- pores / fine relief
    dp, dg = cells(P, 15.0, 31, skin); pore = (1 - smoothstep(.12, .42, dp)); pw = .35 + head * (.9 * g((2.0, 1.8, -3.0), (1.8, 2, 1.6)) + .5 * g((0, 1.4, 4.0), (4, 2, 3))) ; pw = np.where(arm, .35, pw); a.h -= .0024 * pore * pw * skin; a.h += .0016 * n3 * skin; dg2, dl = cells(P, 7.0, 37, skin); a.h -= .0014 * (1 - smoothstep(.0, .10, dl)) * skin
    a.h -= .010 * crease; col = mix(col, col * np.array([.80, .70, .66], F), .45 * crease)
    fl = np.exp(-.5 * ((z - 4.6 - .18 * np.sin(x * 1.1)) / .05) ** 2) + np.exp(-.5 * ((z - 5.7 - .15 * np.sin(x * .9 + 1)) / .05) ** 2); a.h -= .0035 * fl * head * g((0, 1.4, 5.1), (3.0, 2, 1.4))                      # faint forehead lines
    for (c0, c1) in (((1.95, 1.6, -4.3), (3.0, .6, -6.3)),): d, _ = polydist(X, np.array([c0, ((c0[0] + c1[0]) / 2 + .15, (c0[1] + c1[1]) / 2 + .1, (c0[2] + c1[2]) / 2), c1]), .8); a.h -= .010 * np.exp(-.5 * (d / .10) ** 2) * head
    # palm lines
    for q in ([(8.2, 1.6), (7.2, .4), (6.6, -1.4), (6.9, -3.1)], [(6.9, 2.7), (5.6, 1.2), (4.4, -.8), (3.6, -2.6)], [(6.6, 2.8), (4.4, 1.6), (2.4, .7), (.9, .4)]):
        c = catmull(np.array([(u, v, 0) for u, v in q], float), 20); M = L.copy(); M[:, 2] = 0; d, _ = polydist(M, c, .5); k = np.exp(-.5 * (d / .045) ** 2) * palm; a.h -= .016 * k; col = mix(col, col * np.array([.78, .66, .62], F), .5 * k)
    # -------------------------------------------------------------- lips
    lm = smoothstep(2.62, 3.02, lipc) * head; inner = smoothstep(5.2, 6.2, lipc); ridg = vn(np.stack([H[:, 0] * 5.2, z * 1.1, y * .6], 1), 1.0, 41); lipcol = np.array([.560, .270, .245], F) * (1 + .07 * n2 + .10 * ridg)[:, None]; lipcol = mix(lipcol, np.array([.40, .15, .145], F), inner); col = mix(col, lipcol, lm * .92); a.h += lm * (.0075 * ridg + .003 * n3); a.h += .012 * np.exp(-.5 * ((lipc - 2.85) / .16) ** 2) * head * (lipc > 1); a.rough = np.where(lm > .02, a.rough * (1 - lm) + lm * (.36 + .06 * ridg), a.rough)
    # -------------------------------------------------------------- eyes: shadow, liner, waterline
    upl = (z > -.06 - .02 * x).astype(F); ea, eb, er = HS.eye_angles(X.astype(float)); inr = (er < 3.2) & head; ca = np.clip(ea, HS._u[0, 0], HS._u[-1, 0]); abv = np.where(inr, (eb - HS.B_UP(ca)) * HS.EYE_R, 9).astype(F); blw = np.where(inr, (HS.B_LO(ca) - eb) * HS.EYE_R, 9).astype(F); lt = smoothstep(-.9, .9, ea).astype(F); sh = np.where(abv > -.05, np.exp(-.5 * (np.maximum(abv, 0) / (.24 + .20 * lt)) ** 2) * (.34 + .34 * lt), 0) + np.where(blw > -.05, np.exp(-.5 * (np.maximum(blw, 0) / .16) ** 2) * (.10 + .34 * lt), 0); sh *= np.exp(-.5 * (np.maximum(np.abs(ea - .15) - .95, 0) / .24) ** 2).astype(F) * smoothstep(3.0, 1.9, er).astype(F);
    col = mix(col, col * np.array([.52, .40, .40], F), sh * head); lat = smoothstep(2.0, 4.8, x); ln = smoothstep(4.62, 4.95, eyec) * (1 - smoothstep(5.55, 5.95, eyec)) * (upl + (1 - upl) * (.35 + .55 * lat)); wing = np.exp(-.5 * (polydist(X, np.array([(4.85, -.25, .10), (5.35, -.55, .36), (5.6, -.75, .55)]), .5)[0] / .055) ** 2); ln = np.maximum(ln * head, wing * head * .9); col = mix(col, np.array([.045, .035, .038], F), np.clip(ln, 0, 1) * .93); wl = smoothstep(5.6, 6.0, eyec) * head; col = mix(col, np.array([.62, .36, .33], F), wl * .85); a.rough = np.where(eyec > 5.5, .26, a.rough)
    car = g((1.86, .05, -.24), (.16, .5, .13)); col = mix(col, np.array([.70, .34, .32], F), np.clip(car, 0, 1) * (eyec > 3.5) * .8)
    # -------------------------------------------------------------- brows
    st = brow_strokes(rng); near = head & (z > 1.2) & (z < 3.4) & (x > .8) & (x < 6.0) & (y > -2.2); k = np.where(near)[0]; A = np.zeros(len(k), F); u, v = x[k], z[k]; right = H[k, 0] < 0
    for (x0, z0, x1, z1, w) in st:
        dx, dz = x1 - x0, z1 - z0; t = np.clip(((u - x0) * dx + (v - z0) * dz) / (dx * dx + dz * dz), 0, 1); bend = .05 * np.sin(np.pi * t); d = np.hypot(u - x0 - t * dx, v - z0 - t * dz - bend); A = np.maximum(A, np.clip(1.4 - d / (w * (1.15 - .75 * t)), 0, 1))
    under = np.zeros(len(k), F); under = band(v - Curve1D([1.15, 2.2, 3.4, 4.4, 5.55], [1.72, 1.98, 2.28, 2.30, 1.72])(u), .05, Curve1D([1.15, 1.7, 2.8, 4.0, 5.0, 5.55], [.50, .66, .62, .46, .26, .06])(u), .10) * smoothstep(1.0, 1.6, u) * smoothstep(5.55, 5.1, u); scar = np.where(right, np.exp(-.5 * (((u - 3.92) + .28 * (v - 2.4)) / .075) ** 2), 0); A = np.maximum(A * .92, under * .42) * (1 - scar); c = col[k]; c = mix(c, np.array([.125, .088, .072], F), A); c = mix(c, np.array([.74, .54, .45], F), scar * .5 * (np.abs(v - 2.4) < .9)); col[k] = c; a.h[k] += .010 * A - .008 * scar; a.rough[k] += .12 * A
    # -------------------------------------------------------------- scalp: stubble fade, hair base, parting
    th = np.degrees(np.arctan2(x, y + 6.6)); hl = Curve1D([0, 25, 42, 58, 70, 80, 92, 112, 135, 180], [7.35, 7.05, 6.0, 4.4, 2.4, -.6, -1.4, -2.6, -5.8, -7.6])(th); hm = smoothstep(-.55, .85, z - hl + .16 * vn(P, 1.6, 51) + .10 * vn(P, 6, 52)) * a.region('face', 'scalp', 'neck'); hx = H[:, 0]; part = 3.05 - .02 * (y + 6) ** 2 * .1; top = hm * smoothstep(.10, -.10, hx - part) * smoothstep(3.0, 4.6, z + .25 * (hx < -3) * 0); under_ = hm * (hx < part) * smoothstep(-4.5, 1.0, z - .10 * y); dh, _ = cells(P, 13.0, 61, hm > .01); dots = 1 - smoothstep(.10, .34, dh); fade = hm * smoothstep(-6.5, 4.5, z - hl * .15 + .2 * (y + 6))
    stub = np.clip(fade * (.40 + .55 * dots * smoothstep(0, .5, hm)), 0, .88); col = mix(col, np.array([.190, .172, .168], F), stub * (1 - top)); cover = np.maximum(top, .85 * under_ * smoothstep(1.5, 4.0, z)); streak = .5 + .5 * vn(np.stack([hx * 1.2 + y * 3.2, y * 9 + hx * 2, z * 3], 1), 1.0, 63); col = mix(col, np.array([.40, .375, .355], F) * (.55 + .55 * streak)[:, None], cover * .94); a.h += .0045 * dots * stub; a.rough += hm * .10
    line = np.exp(-.5 * ((hx - part - .04) / .055) ** 2) * hm * smoothstep(7.5, 9.0, z); col = mix(col, np.array([.62, .45, .37], F), line * .7)
    # -------------------------------------------------------------- cyber inlay on the left temple / cheek
    proj = lambda q: project(lambda p: HS.head_sdf(p, eyes=False), catmull(np.array(q, float), 40), 5); inl = np.zeros(a.n, F); nod = np.zeros(a.n, F); left = head & (H[:, 0] > 2)
    for q in ([(6.75, -2.3, 3.4), (6.55, -1.9, 1.2), (5.9, -1.3, -1.7), (5.35, -1.35, -3.6), (5.15, -2.5, -5.6)], [(6.2, -1.6, -.4), (7.0, -3.6, -.5), (7.35, -5.2, -.3)]): d, _ = polydist(H, proj(q), .4); inl = np.maximum(inl, np.clip(1.5 - d / .030, 0, 1) * left); a.h -= .012 * np.exp(-.5 * (d / .05) ** 2) * left
    for q in ((6.75, -2.3, 3.4), (5.62, -1.3, -2.6), (5.15, -2.5, -5.6), (7.35, -5.2, -.3)): c = proj([q, q, q])[0]; d = np.linalg.norm(H - c, axis=1); nod = np.maximum(nod, np.clip((.20 - d) / .025, 0, 1) * left); core = np.clip((.085 - d) / .02, 0, 1) * left; a.emi = np.maximum(a.emi, core); a.h += .018 * np.clip((.20 - d) / .05, 0, 1) * left - .02 * np.clip((.10 - d) / .03, 0, 1) * left
    mt = np.maximum(inl, nod); col = mix(col, np.array([.58, .55, .52], F), mt); a.metal = np.maximum(a.metal, mt); a.rough = np.where(mt > .3, .30, a.rough); col = mix(col, np.array([.03, .05, .06], F), a.emi)
    # -------------------------------------------------------------- arm tattoo (ink)
    ta = (P - SK.SHOULDER) @ SK.UARM_DIR; fa = (P - SK.ELBOW) @ SK.FARM_DIR; fw = SK.unit(np.array([0, 1.0, 0]) - SK.UARM_DIR * SK.UARM_DIR[1]); up = np.cross(SK.UARM_DIR, fw); up = up if up[2] > 0 else -up; c = P - SK.SHOULDER - ta[:, None] * SK.UARM_DIR; ph = np.degrees(np.arctan2(c @ up, c @ fw)); ink = np.zeros(a.n, F); e = .02
    ink = np.maximum(ink, band(ta, 11.6, 12.5, e)); ink = np.maximum(ink, band(ta, 12.85, 13.0, e)); tri = np.abs(((ph / 24) % 1) - .5) * 2; ink = np.maximum(ink, band(ta - 13.35 - 1.5 * tri, 0, .62, e)); ink = np.maximum(ink, band(ta, 15.75, 15.9, e)); ink *= a.region('arm') * (fa < 0)
    c = P - SK.ELBOW - fa[:, None] * SK.FARM_DIR; u2 = np.degrees(np.arctan2(c @ SK.HAND_Z, c @ SK.HAND_Y)); s = np.radians(u2 - 78) * 3.1                 # cm around the outside of the forearm
    def tr(pts, w=.055):
        q = np.array(pts, float); d = np.full(a.n, 9.0, F)
        for (p0, p1) in zip(q, q[1:]): ab = p1 - p0; t = np.clip(((s - p0[0]) * ab[0] + (fa - p0[1]) * ab[1]) / (ab @ ab), 0, 1); d = np.minimum(d, np.hypot(s - p0[0] - t * ab[0], fa - p0[1] - t * ab[1]))
        return np.clip(1.5 - d / w, 0, 1), d
    fm = a.region('arm') & (fa > 3) & (fa < 23)
    for q in ([(0, 5), (0, 9), (.8, 10), (.8, 16.5)], [(.5, 5), (.5, 7.6), (1.5, 8.8), (1.5, 13)], [(-.5, 5), (-.5, 11), (-1.3, 12), (-1.3, 18)], [(-1.0, 5), (-1.0, 8), (-2.0, 9.2), (-2.0, 12.2)], [(.2, 11.5), (.2, 14), (-.4, 14.8), (-.4, 19.5)]): k, _ = tr(q); ink = np.maximum(ink, k * fm); cx, cy = q[-1]; d = np.hypot(s - cx, fa - cy); ink = np.maximum(ink, np.clip(1.5 - np.abs(d - .2) / .045, 0, 1) * fm)
    ink *= .80 + .12 * n2; col = mix(col, np.array([.115, .125, .150], F), np.clip(ink, 0, 1) * .86)
    # -------------------------------------------------------------- nails
    col = mix(col, np.array([.085, .092, .110], F), nail); a.rough = np.where(nail > .4, .20, a.rough); a.h += .030 * nail - .012 * nedge * (1 - nail); col = mix(col, col * np.array([.72, .60, .56], F), nedge * (1 - nail) * .6)
    # -------------------------------------------------------------- mouth interior
    # roughness doubles as a mask for the Unreal material: below .24 (enamel) no skin scattering, above .9 (cavity, inner sides) no highlights, because light reaches those places only through the head
    te = a.region('teeth'); gu = a.region('gum'); to = a.region('tongue'); mb = a.region('mouthbag'); up_ = a.inpart('teeth_u', 'gum_u'); mouth = te | gu | to | mb
    U, Vt, Li = np.full(a.n, 9.0, F), np.zeros(a.n, F), np.zeros(a.n, F); kind = np.zeros(a.n, F); q = X * 1.0; nx = a.N * np.stack([np.where(H[:, 0] < 0, -1, 1), np.ones(a.n), np.ones(a.n)], 1).astype(F)
    for upper in (True, False):
        m = (te | gu) & (up_ == upper)
        for i, (c, tan, nrm, w, h, d) in enumerate(EX.tooth_frames(upper)):
            u = np.abs((q[m] - c) @ tan) / (.5 * w); g_ = u < U[m]; j = np.where(m)[0][g_]; U[j] = u[g_]; Vt[j] = (q[j, 2] - c[2]) * (1 if upper else -1) / h; Li[j] = nx[j] @ nrm; kind[j] = i
    lab = smoothstep(-.25, .15, Li); back = smoothstep(.9, -1.7, y); gap = smoothstep(.80, 1.02, U); neck = smoothstep(.62, .98, Vt); tip = smoothstep(.20, .02, Vt)
    tc = np.array([.825, .750, .672], F) * (1 + .03 * n2)[:, None]; tc = mix(tc, np.array([.79, .675, .555], F), np.clip(neck * .8 + .30 * (kind == 2), 0, 1)); tc = mix(tc, np.array([.72, .70, .685], F), .40 * tip); tc = mix(tc, np.array([.42, .25, .19], F), np.clip(.62 * gap ** 1.5 + .50 * neck ** 3, 0, .8))
    tc *= ((1 - .72 * back) * (.22 + .78 * lab) * np.where(up_, 1.0, .80))[:, None]; tc = np.where(up_[:, None], tc, tc * np.array([1.05, .97, .88], F))
    col = np.where(te[:, None], tc, col); a.rough = np.where(te, np.where(lab > .5, .19, 1.0), a.rough); a.h = np.where(te, .004 * vn(P * np.array([4, 4, .6], F), 1, 71) - .012 * smoothstep(.80, 1.0, U), a.h)
    gc = np.array([.56, .245, .235], F) * (1 + .12 * n2)[:, None]; gc = mix(gc, gc * np.array([.62, .50, .50], F), np.exp(-.5 * ((Vt - 1.0) / .10) ** 2)); col = np.where(gu[:, None], gc * ((1 - .75 * back) * (.20 + .80 * lab))[:, None], col); a.rough = np.where(gu, np.where(lab > .5, .27, 1.0), a.rough)
    dt, _ = cells(P, 11, 73, to); under = smoothstep(.10, -.45, a.N[:, 2]); deep_ = smoothstep(.45, -2.6, y); tg = mix(np.array([.66, .345, .33], F) * (1 + .10 * n2 - .10 * (dt < .3))[:, None], np.array([.70, .31, .30], F), under); tg = tg * (1 - .16 * np.exp(-.5 * (H[:, 0] / .10) ** 2) * (1 - under))[:, None]
    col = np.where(to[:, None], tg * (1 - (.78 - .48 * under) * deep_)[:, None], col); a.rough = np.where(to, .38 + .62 * smoothstep(-.8, -2.0, y), a.rough); a.h = np.where(to, .008 * (1 - smoothstep(.1, .5, dt)) * (1 - under), a.h)
    col = np.where(mb[:, None], np.array([.52, .205, .19], F) * (1 - .50 * smoothstep(.6, -4.2, y))[:, None], col); a.rough = np.where(mb, 1.0, a.rough); nc = a.A[:, 2]; deep = smoothstep(.95, 1.9, nc) * head; col = mix(col, np.array([.13, .050, .042], F), deep * .92); red_ = smoothstep(.3, 1.1, nc) * (1 - deep) * head; col = mix(col, np.array([.50, .26, .22], F), red_ * .55)
    ao = np.clip(a.ao * 1.15, 0, 1); a.ao = np.where(te, .95 - .60 * back, np.where(gu, .80 - .55 * back, np.where(to, .95 - .70 * deep_ * (1 - under), np.where(mb, .85 - .45 * smoothstep(.6, -4.2, y), np.maximum(ao, .30))))); cav = np.where(mouth, 1, 1 - .28 * (1 - np.clip(ao * 1.25, 0, 1))); col *= cav[:, None].astype(F)
    # mouth/eye openings read as occluded in the A-pose bake because lids and lips touch: lift them
    a.ao = np.where(((eyec > 4) | (lipc > 4)) & ~mouth, np.maximum(a.ao, .72), a.ao); a.ao = np.where((lipc > 4.9) & ~mouth, .30, a.ao); a.rough = np.where(head & (lipc > 4.7) & ~mouth, .62, a.rough); a.col = col; a.icoA[:] = 0; a.icoB[:] = 0; a.acc[:] = 0
    write_set(a, out, 'Skin', 1.0, mask=False); em = a.image(np.stack([a.emi, np.zeros(a.n, F), np.zeros(a.n, F)], 1)); orm = np.asarray(__import__('PIL.Image', fromlist=['Image']).open(os.path.join(out, 'T_Operative_Skin_ORM.png'))) / 255.; save_png(os.path.join(out, 'T_Operative_Skin_ORM.png'), np.concatenate([orm, em[..., :1]], -1))   # alpha = emissive inlay
    print('skin painted', res, round(time.time() - t0, 1), 's')

if __name__ == '__main__': paint(sys.argv[1], sys.argv[2], int(sys.argv[3]))
