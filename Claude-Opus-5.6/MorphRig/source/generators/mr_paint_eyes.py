"""MORPHRIG step 2c: eye set. Circular layout (see mr_extras.eyeball): radius -> polar angle on the eyeball."""
import sys, os, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from mr_tex import save_png, vn, noise, smoothstep, mix, band
import mr_extras as X, mr_head_sculpt as HS
F = np.float32

def paint(out, res=1024, seed=3):
    t0 = time.time(); yy, xx = np.meshgrid(np.arange(res), np.arange(res), indexing='ij'); u = (xx + .5) / res - .5; v = .5 - (yy + .5) / res; rho = np.hypot(u, v).ravel().astype(F); th = np.arctan2(v, u).ravel().astype(F); ph = np.interp(rho, X.EYE_RHO, X.EYE_PHI).astype(F); r = ph * HS.EYE_R; n = len(r); rng = np.random.default_rng(seed)          # r: arc distance from the pupil centre in cm
    R = np.radians(25.8) * HS.EYE_R; PU = .245; q = r / R; c, s = np.cos(th), np.sin(th)
    fib = vn(np.stack([c * 26, s * 26, q * 2.2], 1), 1.0, 3) * .6 + vn(np.stack([c * 60, s * 60, q * 3.0], 1), 1.0, 5) * .4; blot = noise(np.stack([c * 3, s * 3, q * 3], 1), 1.0, 3, 9); fl = smoothstep(.62, .40, q + .06 * fib)                           # collarette
    iris = np.repeat(np.array([[.30, .42, .42]], F), n, 0) * (1 + .38 * fib + .14 * blot)[:, None]; iris = mix(iris, np.array([.52, .36, .17], F) * (1 + .35 * fib)[:, None], fl * .80); iris *= (1 - .62 * smoothstep(.80, 1.0, q))[:, None]; iris *= (.72 + .45 * smoothstep(-.9, .9, -s * q))[:, None]
    scl = np.repeat(np.array([[.765, .725, .700]], F), n, 0) * (1 + .03 * noise(np.stack([u.ravel(), v.ravel(), 0 * u.ravel()], 1), 14, 3, 11))[:, None]; far = smoothstep(R * 1.05, R * 2.3, r); scl = mix(scl, np.array([.66, .47, .43], F), far * .60 * (.65 + .35 * np.abs(c)))
    ves = np.zeros(n, F).reshape(res, res)                                                                                            # vessels: random walks from the rim inwards
    for k in range(46):
        a = rng.choice([0, np.pi]) + rng.normal(0, .55); p = .43; w = rng.uniform(.5, 1.0)
        for i in range(150):
            a += rng.normal(0, .020); p -= .0011; x, y = int((.5 + p * np.cos(a)) * res), int((.5 - p * np.sin(a)) * res)
            if p < .245 or not (1 <= x < res - 1 and 1 <= y < res - 1): break
            ves[y - 1:y + 2, x - 1:x + 2] = np.maximum(ves[y - 1:y + 2, x - 1:x + 2], w * (1 - i / 190) * np.array([[.2, .5, .2], [.5, 1, .5], [.2, .5, .2]]))
    scl = mix(scl, np.array([.70, .30, .27], F), ves.ravel() * .42); lim = smoothstep(R * .93, R * 1.06, r + .012 * fib); col = mix(iris, scl, lim); dark = np.exp(-.5 * ((r - R * .985) / .055) ** 2); col = mix(col, np.array([.10, .12, .13], F), dark * .72); pu = 1 - smoothstep(PU * .94, PU * 1.05, r + .006 * fib); col = mix(col, np.array([.012, .012, .014], F), pu)
    ring = band(r, .455, .478, .006) * (1 - smoothstep(.28, .34, np.abs(((th / (2 * np.pi) * 12) % 1) - .5) * 1.0)); rough = np.where(r < R * 1.02, .07, .16).astype(F); I = lambda a: a.reshape(res, res, -1) if a.ndim > 1 else a.reshape(res, res)
    os.makedirs(out, exist_ok=True); save_png(os.path.join(out, 'T_Operative_Eyes_BaseColor.png'), I(col)); hgt = .010 * fib * (1 - lim) * (1 - pu); g = I(hgt.astype(F)); px = .0036; dx = (np.roll(g, -1, 1) - np.roll(g, 1, 1)) / (2 * px); dy = (np.roll(g, -1, 0) - np.roll(g, 1, 0)) / (2 * px); nn = np.stack([-dx, dy, np.ones_like(dx)], -1) * [.25, .25, 1]; nn /= np.linalg.norm(nn, axis=-1, keepdims=True)
    save_png(os.path.join(out, 'T_Operative_Eyes_Normal.png'), nn * .5 + .5); save_png(os.path.join(out, 'T_Operative_Eyes_ORM.png'), np.concatenate([I(np.stack([np.ones(n), rough, np.zeros(n)], 1)), I(ring.astype(F))[..., None]], -1)); print('eyes painted', round(time.time() - t0, 1), 's')

if __name__ == '__main__': paint(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1024)
