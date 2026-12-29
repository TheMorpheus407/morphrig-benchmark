"""MORPHRIG step 2d: suit set (undersuit, vest, trousers, boots, webbing, pouches)."""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from mr_tex import *
from mr_tex import vn
import mr_tex as T, mr_skeleton as SK, mr_hard as HD
F = np.float32
C = lambda *v: np.array(v, F)

def seam(a, m, d, s=None, w=.055, depth=.030, stitch=.34, both=True):
    """fabric seam: groove at d = 0 with puckering and stitched rows at +-stitch. d signed distance (cm), s coordinate along"""
    k = m & (np.abs(d) < 1.6); D = d[k]; g = np.exp(-.5 * (D / w) ** 2); a.h[k] -= depth * g; a.h[k] += depth * .55 * np.exp(-.5 * ((np.abs(D) - .16) / .09) ** 2); a.col[k] *= (1 - .42 * g)[:, None]
    if s is not None:
        S = s[k]; a.h[k] += .006 * np.sin(S * 7.0 + 2 * np.sin(S * 1.7)) * np.exp(-.5 * (D / .45) ** 2)
        for o in ((stitch, -stitch) if both else (stitch,)): st = np.exp(-.5 * ((D - o) / .042) ** 2) * smoothstep(.12, .20, np.abs(((S / .46) % 1) - .5) * -1 + .5); a.h[k] += .014 * st; a.col[k] = mix(a.col[k], C(.30, .30, .29), st * .55)

def ribs(a, m, u, p, amp, soft=1.0):
    v = .5 + .5 * np.cos(u[m] / p * 2 * np.pi); a.h[m] += amp * v ** soft; a.col[m] *= (.80 + .20 * v)[:, None]

def paint(cache, out, res):
    t0 = time.time(); a = T.load(cache, 'suit', res); P = a.P; x, y, z = P.T; ax = np.abs(x); n1 = noise(P, .16, 3, 1); n2 = noise(P, .9, 4, 2); n3 = noise(P, 7.0, 2, 3); R = a.region; col = a.col; front = a.N[:, 1] > .1
    ph = np.degrees(np.arctan2(x, y + 1.0)); arc = np.radians(ph) * 13.5
    def base(m, c, r, var=.10): col[m] = c * (1 + var * n2[m] + .06 * n1[m] + .05 * n3[m])[:, None]; a.rough[m] = r + .06 * n2[m] + .03 * n3[m]
    slate, slate2, knit, trou, trou2, boot, rub, web = C(.150, .180, .212), C(.098, .112, .130), C(.088, .093, .104), C(.178, .176, .162), C(.112, .116, .118), C(.118, .110, .102), C(.055, .055, .058), C(.076, .078, .082)
    # ---------------------------------------------------------------- undersuit
    us = R('undersuit', 'neckband'); base(us, knit, .82); ribs(a, us, arc, .42, .020)
    for zz in (106.4,): d = z - zz - .35 * np.cos(np.radians(ph) * 2); seam(a, us & (z < 111), d, arc, .05, .02)
    sl = R('sleeve', 'cuff'); base(sl, knit, .80); q = np.stack([ax, y, z], 1) - SK.SHOULDER; t = q @ SK.UARM_DIR; r = q - t[:, None] * SK.UARM_DIR; an = np.degrees(np.arctan2(r @ HD.FU.R[:, 2], r @ HD.FU.R[:, 1])); s4 = np.radians(an) * 4.6; mesh = sl & (np.abs(an - 20) < 46); ribs(a, sl & ~mesh, t, .40, .018); hx = np.maximum(np.abs(((s4 / .5) % 1) - .5), np.abs(((t / .5 + .5 * (np.floor(s4 / .5) % 2)) % 1) - .5)); a.h[mesh] -= .022 * smoothstep(.36, .16, hx[mesh]); col[mesh] *= (1 - .35 * smoothstep(.36, .16, hx[mesh]))[:, None]
    for v in (-28, 68, 180): seam(a, sl & (t < 17), np.radians((an - v + 180) % 360 - 180) * 4.6, t, .05, .024)
    cf = R('cuff'); base(cf, slate, .60); a.h[cf] += .03 * np.exp(-.5 * ((t[cf] - 17.9) / .16) ** 2)
    # ---------------------------------------------------------------- vest
    ve = R('vest', 'hem', 'collar'); base(ve, slate, .60, .12); rip = np.minimum(np.abs(((arc / .95) % 1) - .5), np.abs(((z / .95) % 1) - .5)); v_ = R('vest', 'hem'); a.h[v_] += .0065 * (1 - smoothstep(.02, .07, rip[v_])); a.h[ve] += .0035 * n3[ve]
    yz = np.where(y > -1.5, 142.0 - .16 * ax, 143.6 - .10 * ax); yoke = R('vest') & (z > yz); base(yoke, slate2, .74); u, w = arc / 1.5 + z / 1.5, arc / 1.5 - z / 1.5; ql = np.minimum(np.abs((u % 1) - .5), np.abs((w % 1) - .5)); a.h[yoke] += .055 * smoothstep(0, .42, ql[yoke]) ** .7; a.col[yoke] *= (1 - .35 * (1 - smoothstep(.01, .07, ql[yoke])))[:, None]
    sidep = R('vest', 'hem') & (np.abs(np.abs(ph) - 90) < 19) & (z < 134); base(sidep, knit * 1.1, .80); ribs(a, sidep, z, .55, .030); seam(a, v_, z - yz, arc); 
    for e in (71, 109): seam(a, v_ & (z < 135), np.radians(np.abs(ph) - e) * 13.5, z)
    zx = 4.6 - (z - 113) * .170; dz = (x - zx) / np.sqrt(1 + .17 ** 2); fz = R('vest', 'hem', 'collar') & front & (z < 149); pl = fz & (dz > -.35) & (dz < 1.75); a.h[pl] += .10 * smoothstep(-.35, -.15, dz[pl]) * (1 - smoothstep(1.55, 1.75, dz[pl])); a.acc[fz] = np.maximum(a.acc[fz], band(dz[fz], 1.95, 2.13, .02)); seam(a, fz, dz - 1.75, z, .04, .02, .25); seam(a, fz, dz + .35, z, .04, .025, .3)
    tee = fz & (np.abs(dz - .15) < .21); k = (z[tee] / .34) % 1; tm = (np.abs(k - .5) < .30).astype(F); col[tee] = mix(np.repeat(C(.04, .04, .045)[None], tee.sum(), 0), C(.50, .50, .50), tm); a.metal[tee] = tm; a.rough[tee] = .36; a.h[tee] += .05 * tm
    for (x0, x1, z0, z1) in ((-11.8, -5.2, 115.6, 121.6), (6.6, 12.4, 115.8, 122.0)):                                                    # pockets with flaps
        px, pz = (x - (x0 + x1) / 2) / ((x1 - x0) / 2), (z - (z0 + z1) / 2) / ((z1 - z0) / 2); e = np.maximum(np.abs(px), np.abs(pz)); m = v_ & front & (e < 1.12); dd = (np.maximum(np.abs(x - (x0 + x1) / 2) - (x1 - x0) / 2, np.abs(z - (z0 + z1) / 2) - (z1 - z0) / 2)); a.h[m] += .11 * smoothstep(.05, -.18, dd[m]); seam(a, m, dd + .10, x + z, .05, .02, -.30, False); fl = m & (z > z1 - 2.0 - .0 * x); a.h[fl] += .06 * smoothstep(z1 - 2.0, z1 - 1.8, z[fl]); seam(a, m, z - (z1 - 2.0), x, .05, .03, .28, False)
    spn = v_ & (y < -2) & (ax < 3.4) & (z < 123.5); base(spn, knit * 1.1, .8); ribs(a, spn, z, .6, .03); seam(a, v_ & (y < -2) & (z < 124), ax - 3.4, z)
    he = R('hem'); ribs(a, he, arc, .36, .014); co = R('collar'); a.acc[co] = np.maximum(a.acc[co], band(a.N[co][:, 2], .72, 1.5, .05) * .0); a.h[co] += .012 * vn(P[co] * F(1.2), 1, 8)
    lab = v_ & front & (x > -11.6) & (x < -4.6) & (z > 134) & (z < 141); u, v = x[lab] + 8.0, z[lab] - 137.2; bg = (np.maximum(np.abs(u) - 2.5, np.abs(v) - 1.05) < 0).astype(F); tx = stamp(T.text('MR-07'), u, v, 0, .18, 1.0); ln = band(v, -.78, -.62, .02) * (np.abs(u) < 2.0); col[lab] = mix(col[lab], C(.055, .06, .068), bg); col[lab] = mix(col[lab], C(.66, .66, .62), np.maximum(tx, ln * .6) * bg); a.h[lab] += .02 * bg; a.rough[lab] = np.where(bg > .5, .55, a.rough[lab])
    # ---------------------------------------------------------------- trousers
    tr = R('trousers'); base(tr, trou, .84, .14); c = np.interp(z, [10.2, 51, 93.5], [9.9, 9.72, 9.0]); cy = np.interp(z, [10.2, 51, 93.5], [-1.6, 1.3, .2]); la = np.degrees(np.arctan2(ax - c, y - cy)); lr = np.interp(z, [30, 50, 70, 90], [5.9, 6.3, 8.3, 10]); ls = np.radians(la) * lr; sx = np.sign(x)
    pan = tr & (np.abs(la - 8) < 56) & (z < 76 - .07 * np.abs(ls) ** 1.5) & (z > 38.5); base(pan, trou2, .72); dg = np.abs((((ls + z) / .62) % 1) - .5); a.h[pan] += .010 * (1 - smoothstep(.05, .16, dg[pan])); edge = np.where(z > 60, z - (76 - .07 * np.abs(ls) ** 1.5), 38.5 - z); seam(a, tr & (np.abs(la - 8) < 58), edge, ls); 
    for e in (-48, 64): seam(a, tr & (z < 76) & (z > 38), np.radians(la - e) * lr, z)
    seam(a, tr & (z < 100), np.radians(la - 96) * lr, z, .05, .03)
    for kz in (58.4, 44.6): seam(a, pan, z - kz - .004 * ls ** 2, ls, .05, .03, .3)
    hp = tr & front & (ax > 5.5) & (z > 88); seam(a, hp, ((z - 99.5) + 1.05 * (ax - 7.2)) / 1.45, ax, .06, .05, .32, False); seam(a, tr & (ax < 1.2) & (y > 0) & (z > 86), x - .1, z, .05, .03, .5, False); seam(a, tr & (y < -3) & (z > 84), x, z, .05, .03); seam(a, tr & (y < -3) & (z > 90), z - 97.4 + .10 * ax, x, .05, .03)
    pk = tr & (x > 0) & (np.abs(la - 96) < 44) & (z > 62) & (z < 82); d = np.maximum(np.abs(np.radians(la - 96) * lr) - 4.4, np.abs(z - 71.5) - 6.2); a.h[pk] += .10 * smoothstep(.05, -.25, d[pk]); seam(a, pk, d + .1, z, .05, .025, -.3, False); a.h[pk & (z > 74.6)] += .07; seam(a, pk & (d < 0), z - 74.6, ls, .05, .03, .3, False); a.acc[pk] = np.maximum(a.acc[pk], band(z[pk], 74.9, 75.3, .03) * band(np.radians(la[pk] - 96) * lr[pk], -.9, .9, .03))
    q = np.stack([ls * .32, z * .75 + .22 * ls * sx, sx * 9], 1); wr = noise(q, 1.0, 4, 31); rd = 1 - np.abs(noise(q * F(1.25) + 5, 1.0, 3, 33)) * 2.2; kb = np.exp(-.5 * ((z - 50) / 8.5) ** 2) * smoothstep(60, 130, np.abs(la)); an_ = smoothstep(46, 33, z); cr = np.exp(-.5 * ((z - 86) / 6.5) ** 2) * (np.abs(la) < 75); amt = .28 + .9 * kb + .75 * an_ + .6 * cr; a.h[tr] += (.085 * wr * amt + .075 * np.clip(rd, -.5, 1) * (amt - .2))[tr]; col[tr] *= (1 + .10 * np.clip(wr, -1, 1) * amt)[tr][:, None]
    # ---------------------------------------------------------------- boots / soles
    bo = R('boot'); base(bo, boot, .56, .16); lk = np.stack([ax - SK.ANKLE[0], y, z], 1); fy = np.radians(SK.FOOT_YAW); L = np.stack([lk[:, 0] * np.cos(fy) - y * np.sin(fy), lk[:, 0] * np.sin(fy) + y * np.cos(fy), z], 1); lf, ll = L[:, 1], L[:, 0]; a.h[bo] += (.012 * noise(P[bo], 2.4, 3, 41)); cap = bo & (lf > 13.2 - .10 * ll ** 2) & (z < 9); base(cap, rub * 1.25, .66); seam(a, bo & (z < 9.5), lf - 13.2 + .10 * ll ** 2, ll, .06, .05, -.35, False); hl = bo & (lf < -3.6 + .16 * (z - 3)) & (z < 14); base(hl, rub * 1.25, .66); seam(a, bo & (z < 15), lf + 3.6 - .16 * (z - 3), z, .06, .05, .35, False); foxz = 4.9 + .35 * np.cos(lf * .3); fx = bo & (z < foxz); base(fx, rub * 1.15, .7); seam(a, bo, z - foxz, lf, .05, .05, .3, False)
    tg = bo & (np.abs(ll) < 2.3) & (lf > 0) & (z > 9.5); ribs(a, tg, z + .55 * lf, .85, .05); 
    for s_ in (1, -1): seam(a, bo & (lf > 0) & (z > 8), ll * s_ - 2.4, z, .05, .04, .3, False)
    so = R('sole'); base(so, rub, .80); gr = np.abs((((lf + .15 * np.abs(ll)) / 1.35) % 1) - .5); lug = so & (z < 1.75); a.h[lug] -= .10 * smoothstep(.20, .10, gr[lug]); col[lug] *= (.72 + .28 * smoothstep(.10, .20, gr[lug]))[:, None]; lift = 1.15 * np.maximum(0, (lf - 13.5) / 7.5) ** 2; ztop = 2.75 + lift * .55 + .5 * smoothstep(3, -4, lf); mid = so & (z > ztop - .62) & (z < ztop - .22); col[mid] = C(.44, .42, .38); a.rough[mid] = .7; bt = so & (a.N[:, 2] < -.6); g2 = np.abs(((ll / 1.6) % 1) - .5); a.h[bt] -= .09 * smoothstep(.16, .08, g2[bt])
    ht = bo & (lf < -5.2) & (np.abs(ll) < 1.0) & (z > 13.5) & (z < 24); a.acc[ht] = np.maximum(a.acc[ht], band(z[ht], 15.0, 22.0, .05) * band(ll[ht], -.45, .45, .04))
    # ---------------------------------------------------------------- webbing, belt, pouches
    wb = R('webbing', 'strap', 'belt', 'strap_h'); base(wb, web, .78, .10); uu = a.uvx * a.scale[:, None]; we = np.sin(uu[:, 0] * 2 * np.pi / .30) * np.sin(uu[:, 1] * 2 * np.pi / .30); a.h[wb] += .014 * we[wb]; col[wb] *= (1 + .16 * we[wb])[:, None]; hw = R('webbing') ; sh = R('strap_h'); Q = (P - SK.STRAP_CHAIN[0]); a.acc[sh] = np.maximum(a.acc[sh], band(np.abs(y[sh] - np.interp(z[sh], SK.STRAP_CHAIN[::-1, 2], SK.STRAP_CHAIN[::-1, 1])), -.1, .26, .03))
    be = R('belt'); ml = np.abs(((arc / 2.6) % 1) - .5); a.h[be] -= .03 * smoothstep(.06, .02, ml[be]); col[be] *= (1 - .3 * smoothstep(.06, .02, ml[be]))[:, None]
    for g, cc, rr in (('pouch', slate * .92, .68), ('pouch_flap', slate2, .74)): m = R(g); base(m, cc, rr); a.h[m] += .006 * (1 - smoothstep(.02, .07, rip[m])) + .02 * vn(P[m] * F(1.1), 1, 51)
    m = R('pouch_flap'); a.acc[m] = np.maximum(a.acc[m], (np.exp(-.5 * ((z[m] - 97.1) / .13) ** 2) > .5) * (a.N[m][:, 2] < .5) * .0)
    for g in ('adjuster', 'buckle', 'strap_tip'): m = R(g); base(m, C(.33, .33, .34), .36, .05); a.metal[m] = 1
    m = R('case'); base(m, C(.075, .078, .086), .46, .06); m = R('buckle_c', 'case_p'); base(m, C(.05, .05, .055), .3, 0); a.acc[m] = 1.0; a.emi[m] = .55
    # ---------------------------------------------------------------- ageing: worn edges, dust, damp hems
    ed = np.clip(a.cv / 1.2, 0, 1) * smoothstep(-.1, .5, n2 + .25 * n3); cl = ~R('adjuster', 'buckle', 'strap_tip', 'buckle_c', 'case_p'); col[cl] = mix(col[cl], col[cl] * 1.7 + .03, (ed * .5)[cl]); du = np.clip(smoothstep(46, 2, z) * (.30 + .5 * smoothstep(-.2, .6, noise(P, .5, 4, 61))) + .16 * smoothstep(.55, 1, a.N[:, 2]) * (z < 100), 0, .55); col[:] = mix(col, C(.36, .325, .275), du * .42 * cl); a.rough += .12 * du * cl
    ao = np.clip(a.ao * 1.2, 0, 1); a.ao = np.clip(ao, .18, 1); col *= (1 - .30 * (1 - ao))[:, None]; a.rough = np.clip(a.rough, .2, .95); write_set(a, out, 'Suit'); print('suit painted', res, round(time.time() - t0, 1), 's')

if __name__ == '__main__': paint(sys.argv[1], sys.argv[2], int(sys.argv[3]))
