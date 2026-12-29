"""MORPHRIG - hair atlas painter: strands drawn one by one (colour, alpha, tangent-space normal, roughness/ao)."""
import numpy as np
from mr_hair import CLUMPS, LASH_U

def paint(res=2048, seed=9):
    rng = np.random.default_rng(seed); H = W = res
    shade = np.zeros((H, W), np.float32); alpha = np.zeros((H, W), np.float32); nx = np.zeros((H, W), np.float32); root = np.zeros((H, W), np.float32); depth = np.zeros((H, W), np.float32)
    yy = np.arange(H)
    def strand(x0, amp, ph, fr, w, v0, v1, br, dp, taper=.35, bend=0.0, y0=0, y1=None):
        """v runs 0 (root, top of image) .. 1 (tip)"""
        y1 = H if y1 is None else y1; v = (yy - y0) / (y1 - y0); m = (v >= v0) & (v <= v1); y = yy[m]; t = (v[m] - v0) / max(v1 - v0, 1e-6)
        x = x0 + amp * np.sin(ph + fr * t * 6.283) + bend * t ** 2; hw = w * np.clip((1 - t) / taper, 0, 1) ** .7 * np.clip(t / .02 + .4, 0, 1)
        R = int(np.ceil(w + 1.5))
        for o in range(-R, R + 1):
            xi = np.round(x).astype(int) + o; d = xi - x; c = np.clip(hw + .5 - np.abs(d), 0, 1); ok = (xi >= 0) & (xi < W) & (c > .02); yi, xk, cc = y[ok], xi[ok], c[ok]
            n = np.clip(d[ok] / np.maximum(hw[ok] + .5, .5), -1, 1); s = br * (1 - .32 * n * n)
            shade[yi, xk] = shade[yi, xk] * (1 - cc) + s * cc; nx[yi, xk] = nx[yi, xk] * (1 - cc) + n * cc * .8; depth[yi, xk] = depth[yi, xk] * (1 - cc) + dp * cc; alpha[yi, xk] = np.maximum(alpha[yi, xk], cc); root[yi, xk] = v[m][ok]
    for ci, (u0, u1) in enumerate(CLUMPS):
        a, b = u0 * W, u1 * W; w = b - a; c = .5 * (a + b); dens = [150, 150, 140, 140, 46, 20][ci]; prof = [1.0, 1.0, .95, .95, .85, .7][ci]
        for k in range(dens):
            f = k / dens                                              # back to front
            x = c + (rng.beta(1.6, 1.6) - .5) * w * .90 * prof; e = abs(x - c) / (w * .5); end = np.clip(1.0 - .34 * e ** 2 - rng.exponential(.10), .42, 1.0); st = rng.uniform(0, .05) * (e > .55)
            conv = (c - x) * rng.uniform(.15, .45)                   # strands converge towards the tip
            strand(x, rng.uniform(1, 6) * res / 2048, rng.uniform(0, 6.28), rng.uniform(.4, 1.3), rng.uniform(1.6, 4.2) * res / 2048 * (1.25 - .45 * f), st, end, (.42 + .58 * f) * rng.uniform(.82, 1.14), f, bend=conv)
    a, b = LASH_U[0] * W, LASH_U[1] * W
    for (v0, v1, cnt, th) in ((1 - .98, 1 - .52, 42, 5.2), (1 - .46, 1 - .04, 30, 3.4)):
        ya, yb = int(v0 * H), int(v1 * H); up = v0 < .3                  # image row 0 = v 1.0
        for k in range(cnt):
            f = (k + rng.uniform(.2, .8)) / cnt; x = a + 6 + (b - a - 12) * f
            # root sits at low v => bottom of the block; draw reversed
            t = np.linspace(0, 1, 260); L = (yb - ya) * rng.uniform(.62, .98) * (.72 + .28 * np.sin(np.pi * f)); y = yb - 3 - L * t if up else ya + 3 + L * t
            if not up: y = yb - 3 - L * t
            xx = x + (f - .45) * 34 * t ** 1.6 * res / 2048 + rng.uniform(-5, 5) * t; hw = th * res / 2048 * (1 - t) ** .7 + .35
            for o in range(-9, 10):
                xi = np.round(xx).astype(int) + o; c = np.clip(hw + .5 - np.abs(xi - xx), 0, 1); ok = (xi >= int(a) + 1) & (xi < int(b) - 1) & (c > .02); yi = np.clip(np.round(y).astype(int), 0, H - 1)
                alpha[yi[ok], xi[ok]] = np.maximum(alpha[yi[ok], xi[ok]], c[ok]); shade[yi[ok], xi[ok]] = .10; nx[yi[ok], xi[ok]] = 0
        r = 7 * res // 2048; alpha[yb - r:yb, int(a) + 3:int(b) - 3] = 1; shade[yb - r:yb, int(a) + 3:int(b) - 3] = .08       # lash line
    return dict(shade=shade, alpha=alpha, nx=nx, v=root, depth=depth, lash_x=int(LASH_U[0] * W))

def finish(d, bleed=10, tip=(.86, .84, .80), mid=(.70, .67, .64), rootc=(.26, .235, .225)):
    """compose sRGB base colour / normal / orm"""
    s = d['shade'][..., None]; v = d['v'][..., None]; tip, mid, rootc = map(np.array, (tip, mid, rootc))
    col = rootc + (mid - rootc) * np.clip(v / .22, 0, 1) ** .8; col = col + (tip - mid) * np.clip((v - .25) / .6, 0, 1); col = col * (.38 + .68 * s)
    L = d['lash_x']; col[:, L:] = np.array([.055, .045, .042])
    # bleed colour outwards so mip-maps do not darken the alpha edge
    a = d['alpha'] > .5; fill = col.copy(); m = a.copy()
    for _ in range(bleed):
        acc = np.zeros_like(fill); cnt = np.zeros(m.shape, np.float32)
        for ax, sh in ((0, 1), (0, -1), (1, 1), (1, -1)): mm = np.roll(m, sh, ax); acc += np.roll(fill, sh, ax) * mm[..., None]; cnt += mm
        g = ~m & (cnt > 0); fill[g] = acc[g] / cnt[g][:, None]; m |= g
    fill[~m] = mid * .5
    n = np.stack([d['nx'] * .75, np.zeros_like(d['nx']), np.sqrt(np.clip(1 - (d['nx'] * .75) ** 2, .05, 1))], -1); nrm = n * .5 + .5
    ao = np.clip(.35 + .65 * d['depth'], 0, 1); ao[:, L:] = 1; rough = np.clip(.52 - .12 * d['shade'], .3, .8); orm = np.stack([ao, rough, np.zeros_like(ao)], -1)
    return np.clip(fill, 0, 1), d['alpha'], nrm, orm

def write(out, res=2048):
    """T_Operative_Hair_{BaseColor(+alpha),Normal,ORM}.png"""
    import os
    from mr_tex import save_png
    os.makedirs(out, exist_ok=True); d = paint(res); c, a, n, o = finish(d); save_png(os.path.join(out, 'T_Operative_Hair_BaseColor.png'), np.concatenate([c, a[..., None]], -1)); save_png(os.path.join(out, 'T_Operative_Hair_Normal.png'), n); save_png(os.path.join(out, 'T_Operative_Hair_ORM.png'), o)

if __name__ == '__main__':
    import sys, time; t = time.time(); write(sys.argv[2], int(sys.argv[3])); print('hair painted', round(time.time() - t, 1), 's')
