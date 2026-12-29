"""MORPHRIG - eyeballs, teeth, gums, tongue (head-local cm) and the vest harness (body cm)."""
import numpy as np
from mr_sdf import *
import mr_head_sculpt as HS, mr_skeleton as SK, mr_body_sculpt as BS
from mr_topo import Cage, orient
from mr_body import project_off
from mr_hard import cage, Fr, rbox, sect

IRIS_R = .66                                  # cm, on the eyeball surface
EYE_PHI = np.radians([0, 5, 10, 15, 20.0, 25.8, 33, 45, 62, 84, 108])
EYE_RHO = np.array([0, .085, .17, .255, .34, .44, .54, .67, .80, .91, 1.0]) * .49      # texture radius per ring

def eyeball(n=20):
    """left eyeball, pole at the pupil. returns cage + uv (one shared circular layout)"""
    C = cage(); C.region = 'eye'; R = HS.EYE_R; c = HS.EYE_C; uv = []; loops = []
    pole = C.add(c + np.array([0, R + .085, 0])); t = np.arange(n) * 2 * np.pi / n
    for ph in EYE_PHI[1:]:
        r = R + .085 * max(0, 1 - (np.degrees(ph) / 25.8) ** 2) if ph < np.radians(25.8) else R
        loops.append(C.addv(c + r * np.stack([np.sin(ph) * np.cos(t), np.full(n, np.cos(ph)), np.sin(ph) * np.sin(t)], 1)))
    U = lambda k, i: (.5 + EYE_RHO[k] * np.cos(t[i % n]), .5 + EYE_RHO[k] * np.sin(t[i % n]))
    for i in range(n): C.quad(pole, loops[0][i], loops[0][(i + 1) % n]); uv.append(np.array([(.5, .5), U(1, i), U(1, i + 1)]))
    for k in range(len(loops) - 1):
        for i in range(n): C.quad(loops[k][i], loops[k + 1][i], loops[k + 1][(i + 1) % n], loops[k][(i + 1) % n]); uv.append(np.array([U(k + 1, i), U(k + 2, i), U(k + 2, i + 1), U(k + 1, i + 1)]))
    C.uv = uv; return C

ARCH_X = np.array([.46, 1.22, 1.84, 2.32, 2.66, 2.92, 3.08]); ARCH_Y = np.array([1.36, 1.16, .74, .14, -.56, -1.42, -2.36])
TW = np.array([.86, .66, .74, .68, .68, .98, .92]); TH_U = np.array([1.02, .88, .98, .80, .74, .68, .62]); TH_L = np.array([.82, .84, .94, .80, .74, .66, .60]); TD = np.array([.42, .40, .52, .62, .66, .84, .82])

TW_L = np.array([.60, .64, .76, .72, .72, 1.02, .96])          # mesio-distal widths of the lower teeth
EDGE_U, EDGE_L = -7.46, -7.34                                   # biting edges: the upper row shows 4 mm below the parted lips, the lower row hides behind the lower lip
#                 half width at the biting edge, at the shoulder of the crown, height of that shoulder: incisors rounded, canines pointed, cusps on the premolars
CROWN = [(.455, .522, .08), (.405, .512, .11), (.18, .470, .21), (.28, .480, .16), (.30, .485, .15), (.42, .515, .10), (.42, .515, .10)]

def lower_arch():
    """centres and tangents of the lower teeth: placed edge to edge along the arch, so no gap can open next to the canines"""
    P = catmull(np.stack([np.concatenate([-ARCH_X[::-1], ARCH_X]) * .93, np.concatenate([ARCH_Y[::-1], ARCH_Y]) - .20], 1), 801); P = P[P[:, 0] >= 0]; L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]); s = (np.cumsum(TW_L) - TW_L / 2) * .985; at = lambda q: np.stack([np.interp(q, L, P[:, 0]), np.interp(q, L, P[:, 1])], 1)
    s = np.minimum(s, L[-1] - .05); T = at(s + .05) - at(s - .05); return at(s), T / np.linalg.norm(T, axis=1, keepdims=True)

def tooth_frames(upper=True):
    """left half: centre on the biting edge, tangent, outward normal, width, crown height, thickness of every tooth (shared by mesh and paint)"""
    out = []
    if not upper: LC, LT = lower_arch()
    for i in range(7):
        h = (TH_U if upper else TH_L)[i]; d = TD[i]
        if upper:
            x, y, w = ARCH_X[i], ARCH_Y[i], TW[i]; j0, j1 = max(i - 1, 0), min(i + 1, 6); tan = SK.unit(np.array([ARCH_X[j1] - ARCH_X[j0], ARCH_Y[j1] - ARCH_Y[j0], 0]) if i > 0 else np.array([1.0, -.16, 0]))
        else: (x, y), tan, w = LC[i], np.array([*LT[i], 0.0]), TW_L[i]
        nrm = np.array([-tan[1], tan[0], 0]); nrm = nrm if nrm[1] > 0 or nrm[0] > 0 else -nrm
        edge = EDGE_U + (.05 if i == 1 else 0) + .035 * max(0, i - 2) if upper else EDGE_L + .03 * max(0, i - 2); out.append((np.array([x, y, edge]), tan, nrm, w, h, d))
    return out

def teeth(upper=True):
    C = cage(); C.region = 'teeth'; sg = -1 if upper else 1
    for s in (1, -1):
        for i, (c, tan, nrm, w, h, d) in enumerate(tooth_frames(upper)):
            f = Fr(c, tan, nrm, (0, 0, -sg)); loops = []; e0, e1, z1 = CROWN[i]
            for zz, a, b, oy in ((0.0, e0, .16, -.05), (z1, e1, .30, 0), (.50 * h, .530, .46, .03), (h, .470, .44, 0), (h + .25, .40, .38, -.02)):
                q = sect(8, a * w, b * d if zz > .3 else (b * d if i > 2 else b * d * .8), 3.0, np.pi / 8); loops.append(C.addv(f(np.stack([q[:, 0], q[:, 1] + oy - d * .35, np.full(8, zz)], 1)) * [s, 1, 1]))
            C.rings(loops, closed=True); C.cap_grid(loops[0])
    return C

def gums(upper=True):
    C = cage(); C.region = 'gum'; xs = np.concatenate([-ARCH_X[::-1], ARCH_X]); ys = np.concatenate([ARCH_Y[::-1], ARCH_Y]); k = 1.0 if upper else .93; dy = 0 if upper else -.20
    P = catmull(np.stack([xs * k, ys + dy], 1), 21); T = np.gradient(P, axis=0); T /= np.linalg.norm(T, axis=1, keepdims=True); N = np.stack([-T[:, 1], T[:, 0]], 1); N = np.where((N[:, 1:2] > 0) | (np.abs(N[:, 1:2]) < .2) & (N[:, :1] * P[:, :1] > 0), N, -N)
    sg = 1 if upper else -1; h = np.interp(np.abs(P[:, 0]), ARCH_X * k, TH_U if upper else TH_L); z0 = EDGE_U if upper else EDGE_L; rows = []
    for off, dz in ((-.02, -.12), (.10, .02), (.15, .35), (.02, 1.0), (-.9, 1.05), (-1.0, .25), (-.72, -.08)) if upper else ((-.02, -.12), (.05, .02), (-.02, .18), (-.26, .42), (-.9, .45), (-1.0, .20), (-.72, -.08)):          # the lower gum ends above the fold of the chin
        rows.append(C.addv(np.stack([P[:, 0] + N[:, 0] * off, P[:, 1] + N[:, 1] * off, z0 + sg * (h + dz)], 1)))
    C.grid(np.array(rows)); return C

def tongue():
    C = cage(); C.region = 'tongue'; ys = [-5.0, -3.9, -2.7, -1.5, -.4, .35, .80]; zc = [-8.6, -7.95, -7.55, -7.45, -7.50, -7.55, -7.58]; w = [1.5, 1.95, 2.05, 1.95, 1.6, 1.12, .55]; h = [.9, .78, .66, .55, .42, .30, .16]; loops = []; n = 12; t = np.arange(n) * 2 * np.pi / n
    for y, z, a, b in zip(ys, zc, w, h):
        cz = np.sin(t); groove = -.16 * b * np.exp(-(np.cos(t) / .3) ** 2) * (cz > 0); loops.append(C.addv(np.stack([a * np.cos(t), np.full(n, y) + .1 * np.cos(t) ** 2 * -1, z + b * cz * (1 - .15 * (cz < 0)) + groove], 1)))
    C.rings(loops, closed=True); C.cap_grid(loops[0]); C.cap_grid(loops[-1]); C.loops = loops; return C

# ------------------------------------------------------------------ harness
def band(C, path, width, fn, h, region, n=14, nw=4, thick=.30, closed=False):
    """webbing strap hugging the surface fn at height h"""
    P = catmull(np.asarray(path, float), 160 if not closed else 200, closed=closed); P = project_off(fn, P, h, 6); P = resample_arclen(P, n, closed); 
    T = np.roll(P, -1, 0) - np.roll(P, 1, 0) if closed else np.gradient(P, axis=0); T /= np.linalg.norm(T, axis=1, keepdims=True); N = normals(fn, P, .4); S = np.cross(T, N); S /= np.linalg.norm(S, axis=1, keepdims=True); C.region = region; rows = []
    top = [project_off(fn, P + S * width * .5 * u, h, 3) for u in np.linspace(-1, 1, nw)]; Nt = [normals(fn, q, .4) for q in top]
    cols = [top[0] - Nt[0] * (thick + .12)] + top + [top[-1] - Nt[-1] * (thick + .12)]
    G = np.array([C.addv(q) for q in cols]); C.grid(G, closed_v=closed)
    if not closed:
        for e in (0, -1):
            a = [G[j, e] for j in range(len(G))]; C.quad(a[0], a[1], a[-2], a[-1]); 
            for j in range(1, (len(a) - 1) // 2): C.quad(a[j], a[j + 1], a[-j - 2], a[-j - 1])
    return G

def harness():
    C = cage(); fn = BS.body_sdf; h = 1.72
    band(C, [(4.6, -14, 141.5), (6.6, -10.8, 147.6), (8.4, -4.4, 152.4), (8.6, .6, 150.2), (8.2, 6, 145.4), (7.6, 10, 140.6)], 3.0, fn, h, 'webbing', 13)
    band(C, [(-4.6, -14, 141.5), (-6.6, -10.8, 147.6), (-8.4, -4.4, 152.4), (-8.6, .6, 150.2), (-8.4, 6, 145.4), (-8.2, 10, 138.4), (-7.4, 11.5, 130.8)], 3.0, fn, h, 'webbing', 15)
    a = np.arange(16) * 2 * np.pi / 16; band(C, np.stack([15 * np.sin(a), 11 * np.cos(a), 121.4 + 1.2 * np.cos(a)], 1), 2.6, fn, h, 'webbing', 36, closed=True)
    band(C, [(11.0, 9, 130.4), (12.8, 5.5, 125.0), (13.8, 1, 122.0)], 2.0, fn, h + .10, 'webbing', 6)
    # adjusters
    for p, yaw in (((-8.4, 9.2, 140.6), 0), ((8.5, 3.6, 147.6), 0), ((-3.6, 12, 122.6), 90), ((4.6, 12, 122.6), 90)):
        q = project_off(fn, np.array([p], float), h + .10, 8)[0]; n = normals(fn, q[None], .4)[0]; up = np.array([0, 0, 1.0]) if yaw == 0 else np.array([1.0, 0, 0]); f = Fr(q, np.cross(up, n), up - n * (up @ n), n); rbox(C, f, (0, 0, .08), (1.85, .95, .22), .1, 'adjuster')
    return C

if __name__ == '__main__':
    for n in ('eyeball', 'teeth', 'gums', 'tongue', 'harness'):
        C = globals()[n](); print(n, len(C.v), sum(len(q) - 2 for q in C.f))
