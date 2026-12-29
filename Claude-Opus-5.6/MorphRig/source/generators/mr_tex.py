"""MORPHRIG - texel-space painting toolkit (numpy).  Rasterises the UV layout and gives every covered texel its rest-pose
position, normal, region and size, so that textures are painted as functions of the 3D surface (no visible UV seams)."""
import os, pickle
import numpy as np
from concurrent.futures import ThreadPoolExecutor
from mr_sdf import vnoise, fbm, smoothstep, peval, lerp
import mr_skeleton as SK

def srgb(c): c = np.clip(np.asarray(c, np.float32), 0, 1); return np.where(c <= .0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - .055)

def convexity(V, F):
    """per vertex: largest convex dihedral angle (radians) of the adjacent edges, 0 on flat or concave spots"""
    fn = []; fc = []
    for q in F: p = V[list(q)]; n = -(np.cross(p[2] - p[0], p[3] - p[1]) if len(q) == 4 else np.cross(p[1] - p[0], p[2] - p[0])); fn.append(n / max(np.linalg.norm(n), 1e-12)); fc.append(p.mean(0))
    ed = {}; out = np.zeros(len(V))
    for i, q in enumerate(F):
        for a, b in zip(q, tuple(q[1:]) + tuple(q[:1])): ed.setdefault((min(a, b), max(a, b)), []).append(i)
    for (a, b), f in ed.items():
        if len(f) == 2:
            i, j = f; c = np.clip(fn[i] @ fn[j], -1, 1); an = np.arccos(c)
            if (fc[j] - fc[i]) @ fn[i] < 0 and an > .15: out[a] = max(out[a], an); out[b] = max(out[b], an)
    return out

class Atlas:
    """texels of one material set"""
    def __init__(s, parts, mat, res, log=True):
        s.res = res; s.mat = mat; P, N, UV, REG, PART, ATT, CV = [], [], [], [], [], [], []; s.regs = []; s.parts = []
        for p in parts:
            if p['mat'] != mat or p['share']: continue
            L = p['lods'][0]; V = np.asarray(L['V'], float); F = L['F']; vn = np.zeros_like(V); pi = len(s.parts); s.parts.append(p['name']); att = p.get('attr'); att = np.zeros((len(V), 3)) if att is None else att
            T, U, G = [], [], []
            for q, u, t in zip(F, L['UV'], L['tag']):
                if t not in s.regs: s.regs.append(t)
                g = s.regs.index(t)
                for k in range(1, len(q) - 1): T.append((q[0], q[k], q[k + 1])); U.append((u[0], u[k], u[k + 1])); G.append(g)
            T = np.array(T); sgn = 1 if p['side'] > 0 else 1
            fn = -np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])                  # left handed space
            for k in range(3): np.add.at(vn, T[:, k], fn)
            vn /= np.maximum(np.linalg.norm(vn, axis=1, keepdims=True), 1e-12); fnn = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
            CV.append(convexity(V, F)[T][..., None]); P.append(V[T]); N.append(vn[T] if p['soft'] else np.repeat(fnn[:, None], 3, 1)); UV.append(np.array(U)); REG.append(np.array(G)); PART.append(np.full(len(T), pi)); ATT.append(att[T])
        P, N, UV, REG, PART, ATT, CV = map(np.concatenate, (P, N, UV, REG, PART, ATT, CV)); X = np.stack([UV[..., 0] * res - .5, (1 - UV[..., 1]) * res - .5], -1)
        a2 = .5 * np.abs(np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0])) if False else .5 * np.abs((X[:, 1, 0] - X[:, 0, 0]) * (X[:, 2, 1] - X[:, 0, 1]) - (X[:, 2, 0] - X[:, 0, 0]) * (X[:, 1, 1] - X[:, 0, 1]))
        a3 = .5 * np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1); scale = np.sqrt(a3 / np.maximum(a2, 1e-6))                    # cm per texel
        lo = np.floor(X.min(1)).astype(int); hi = np.ceil(X.max(1)).astype(int); size = (hi - lo).max(1) + 1; tid, tex, bar = [], [], []; K0 = 0
        for K in (6, 12, 24, 48, 96, 192, 384, 768):
            sel = np.where((size > K0) & (size <= K))[0]; K0 = K; gx, gy = np.meshgrid(np.arange(K), np.arange(K)); step = max(1, int(4e6 // (K * K)))
            for c in range(0, len(sel), step):
                t = sel[c:c + step]; x = lo[t, 0][:, None, None] + gx; y = lo[t, 1][:, None, None] + gy; A, B, C = X[t, 0][:, None, None], X[t, 1][:, None, None], X[t, 2][:, None, None]
                d = (B[..., 1] - C[..., 1]) * (A[..., 0] - C[..., 0]) + (C[..., 0] - B[..., 0]) * (A[..., 1] - C[..., 1]); d = np.where(np.abs(d) < 1e-9, 1e-9, d)
                w0 = ((B[..., 1] - C[..., 1]) * (x - C[..., 0]) + (C[..., 0] - B[..., 0]) * (y - C[..., 1])) / d; w1 = ((C[..., 1] - A[..., 1]) * (x - C[..., 0]) + (A[..., 0] - C[..., 0]) * (y - C[..., 1])) / d; w2 = 1 - w0 - w1
                m = (w0 > -.02) & (w1 > -.02) & (w2 > -.02) & (x >= 0) & (y >= 0) & (x < res) & (y < res); i, j, k = np.where(m); tid.append(t[i]); tex.append(y[m] * res + x[m]); bar.append(np.stack([w0[m], w1[m], w2[m]], 1).astype(np.float32))
        tid, tex, bar = np.concatenate(tid), np.concatenate(tex), np.concatenate(bar); own = np.full(res * res, -1, np.int64); own[tex] = np.arange(len(tex)); tex = np.flatnonzero(own >= 0); u = own[tex]; tid, bar = tid[u], bar[u]; s.idx = tex; s.n = len(tex)
        def I(A):
            A = A.astype(np.float32); out = bar[:, :1] * A[tid, 0]; out += bar[:, 1:2] * A[tid, 1]; out += bar[:, 2:3] * A[tid, 2]; return out
        s.P = I(P); s.N = I(N); s.N /= np.maximum(np.linalg.norm(s.N, axis=1, keepdims=True), 1e-9); s.A = I(ATT); s.cv = I(CV)[:, 0]; s.uvx = np.stack([tex % res, tex // res], 1).astype(np.float32); s.reg = REG[tid].astype(np.int16); s.part = PART[tid].astype(np.int16); s.scale = scale[tid].astype(np.float32)
        if log: print(f'{mat}: {s.n} texels ({s.n / res / res:.2f}), {np.median(1 / s.scale):.0f} px/cm median')
        f = lambda v: np.full(s.n, v, np.float32); s.col = np.zeros((s.n, 3), np.float32); s.rough, s.metal, s.h, s.acc, s.emi, s.icoA, s.icoB, s.ao = f(.5), f(0), f(0), f(0), f(0), f(0), f(0), f(1)
    def region(s, *names):
        ids = [s.regs.index(n) for n in names if n in s.regs]; return np.isin(s.reg, ids)
    def inpart(s, *names):
        ids = [i for i, n in enumerate(s.parts) if any(n == k or (k.endswith('*') and n.startswith(k[:-1])) for k in names)]; return np.isin(s.part, ids)
    def load_ao(s, img):
        """img (h,w) any resolution"""
        h, w = img.shape; y, x = np.divmod(s.idx, s.res); fy, fx = (y + .5) * h / s.res - .5, (x + .5) * w / s.res - .5; y0, x0 = np.clip(np.floor(fy).astype(int), 0, h - 2), np.clip(np.floor(fx).astype(int), 0, w - 2); ty, tx = np.clip(fy - y0, 0, 1), np.clip(fx - x0, 0, 1)
        s.ao = ((img[y0, x0] * (1 - tx) + img[y0, x0 + 1] * tx) * (1 - ty) + (img[y0 + 1, x0] * (1 - tx) + img[y0 + 1, x0 + 1] * tx) * ty).astype(np.float32)
    # ---- output
    def image(s, v, fill=0.0, margin=12):
        v = np.asarray(v, np.float32); one = v.ndim == 1; v = v[:, None] if one else v; im = np.full((s.res * s.res, v.shape[1]), fill, np.float32); im[s.idx] = v; im = im.reshape(s.res, s.res, -1); m = np.zeros(s.res * s.res, bool); m[s.idx] = True; m = m.reshape(s.res, s.res)
        for _ in range(margin):
            acc = np.zeros_like(im); cnt = np.zeros(m.shape, np.float32)
            for ax, sh in ((0, 1), (0, -1), (1, 1), (1, -1)): mm = np.roll(m, sh, ax); acc += np.roll(im, sh, ax) * mm[..., None]; cnt += mm
            g = ~m & (cnt > 0); im[g] = acc[g] / cnt[g][:, None]; m |= g
        return im[..., 0] if one else im
    def normal_image(s, strength=1.0, extra=None):
        """tangent space normal (OpenGL, +Y up) from the height layer (cm)"""
        H = s.image(s.h, margin=4); S = s.image(s.scale, fill=1.0, margin=4); dx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) / (2 * S) * strength; dy = (np.roll(H, -1, 0) - np.roll(H, 1, 0)) / (2 * S) * strength
        n = np.stack([-dx, dy, np.ones_like(dx)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True); return n * .5 + .5

def noise(P, scale, octaves=4, seed=0): return peval(lambda q: fbm(q, octaves, seed=seed), np.asarray(P, np.float32) * scale).astype(np.float32)
def vn(P, scale, seed=0): return peval(lambda q: vnoise(q, seed), np.asarray(P, np.float32) * scale).astype(np.float32)

def cells(P, scale, seed=0, mask=None):
    """worley F1 distance (0 at the cell point) and F2-F1; searches the 8 nearest cells"""
    from mr_sdf import _hash3
    def f(q):
        i = np.floor(q); fr = (q - i).astype(np.float32); i = i.astype(np.int64); sg = np.where(fr < .5, -1, 1).astype(np.int64); d1 = np.full(len(q), 9.0, np.float32); d2 = d1.copy()
        for k in range(8):
            o = sg * np.array([k & 1, (k >> 1) & 1, k >> 2]); c = i + o; h = _hash3(c[:, 0], c[:, 1], c[:, 2], seed); r = np.stack([h, (h * 57.31) % 1.0, (h * 913.7) % 1.0], 1).astype(np.float32); v = o + r - fr; d = np.sqrt((v * v).sum(1)); m = d < d1; d2 = np.where(m, d1, np.minimum(d2, d)); d1 = np.where(m, d, d1)
        return np.stack([d1, d2 - d1], 1)
    P = np.asarray(P, np.float32) * np.float32(scale)
    if mask is None: r = peval(f, P); return r[:, 0], r[:, 1]
    k = np.flatnonzero(mask); r = peval(f, P[k]); a = np.full(len(P), .9, np.float32); b = np.full(len(P), .5, np.float32); a[k], b[k] = r[:, 0], r[:, 1]; return a, b

def groove(d, w, soft=.35): return 1 - smoothstep(w * (1 - soft), w * (1 + soft), np.abs(d))
def band(d, a, b, e): return smoothstep(a - e, a + e, d) * (1 - smoothstep(b - e, b + e, d))
def mix(a, b, t): t = np.asarray(t, np.float32); return a + (np.asarray(b, np.float32) - a) * (t[:, None] if np.ndim(a) == 2 else t)

def polydist(P, pts, maxd=1.0):
    """distance of texels to a 3D polyline and arclength coordinate (only evaluated near the line)"""
    pts = np.asarray(pts, np.float32); d = np.full(len(P), 9.0, np.float32); s = np.zeros(len(P), np.float32); L = np.linalg.norm(np.diff(pts, axis=0), axis=1); cum = np.concatenate([[0], np.cumsum(L)]); lo, hi = pts.min(0) - maxd, pts.max(0) + maxd
    m = (P[:, 0] > lo[0]) & (P[:, 0] < hi[0]); m &= (P[:, 2] > lo[2]) & (P[:, 2] < hi[2]); K = np.flatnonzero(m); Q = P[K]; k2 = (Q[:, 1] > lo[1]) & (Q[:, 1] < hi[1]); K, Q = K[k2], Q[k2]; D, S = d[K], s[K]
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]; l2, h2 = np.minimum(a, b) - maxd, np.maximum(a, b) + maxd; k = np.flatnonzero(((Q > l2) & (Q < h2)).all(1))
        if len(k) == 0: continue
        q = Q[k] - a; ab = b - a; t = np.clip(q @ ab / max(ab @ ab, 1e-9), 0, 1); r = np.linalg.norm(q - t[:, None] * ab, axis=1); u = r < D[k]; D[k[u]] = r[u]; S[k[u]] = cum[i] + t[u] * L[i]
    d[K], s[K] = D, S; return d, s

def save_png(path, im, bits=8):
    """write with Blender when available, else PIL"""
    im = np.clip(im, 0, 1); a = (im * 255 + .5).astype(np.uint8)
    from PIL import Image
    Image.fromarray(a).save(path, optimize=False, compress_level=4)


def load(cache, mat, res):
    """Atlas with AO, cached next to parts.pkl (invalidated by its time stamp)"""
    src = os.path.join(cache, 'parts.pkl'); fn = os.path.join(cache, f'atlas_{mat}_{res}.pkl')
    if os.path.exists(fn) and os.path.getmtime(fn) > os.path.getmtime(src): a = pickle.load(open(fn, 'rb'))
    else: a = Atlas(pickle.load(open(src, 'rb')), mat, res); pickle.dump(a, open(fn, 'wb'), protocol=4)
    ao = os.path.join(cache, 'ao.npz')
    if os.path.exists(ao): a.load_ao(np.load(ao)[mat].astype(np.float32))
    return a

def write_set(a, out, name, normal_strength=1.0, mask=True):
    """BaseColor (sRGB), Normal (OpenGL), ORM (AO, roughness, metallic), Mask (accent, emissive, icon A, icon B)"""
    os.makedirs(out, exist_ok=True); jobs = [('BaseColor', lambda: a.image(np.clip(a.col, 0, 1), .2)), ('Normal', lambda: a.normal_image(normal_strength)), ('ORM', lambda: a.image(np.stack([np.clip(a.ao, 0, 1), np.clip(a.rough, .04, 1), np.clip(a.metal, 0, 1)], 1)))]
    if mask: jobs.append(('Mask', lambda: np.concatenate([a.image(np.stack([a.acc, a.emi, a.icoA], 1), margin=6), a.image(a.icoB, margin=6)[..., None]], -1)))
    with ThreadPoolExecutor(4) as ex: list(ex.map(lambda j: save_png(os.path.join(out, f'T_Operative_{name}_{j[0]}.png'), j[1]()), jobs))

_font = {}
def text(s, px=96):
    """white-on-black mask of a short string (Pillow's bundled CC0 'Aileron' face)"""
    from PIL import Image, ImageDraw, ImageFont
    if px not in _font: _font[px] = ImageFont.load_default(size=px)
    f = _font[px]; b = f.getbbox(s); im = Image.new('L', (b[2] - b[0] + 8, b[3] - b[1] + 8), 0); ImageDraw.Draw(im).text((4 - b[0], 4 - b[1]), s, fill=255, font=f); return np.asarray(im, np.float32) / 255

def stamp(mask, u, v, cx, cy, h, rot=0.0):
    """sample a mask image placed at (cx,cy) with height h (same unit as u,v); returns alpha per texel"""
    r = np.radians(rot); x, y = u - cx, v - cy; x, y = x * np.cos(r) + y * np.sin(r), -x * np.sin(r) + y * np.cos(r); H, W = mask.shape; k = H / h; px, py = x * k + W / 2, H / 2 - y * k; m = (px >= 0) & (py >= 0) & (px < W - 1) & (py < H - 1); out = np.zeros(len(u), np.float32); i, j = py[m].astype(int), px[m].astype(int); fy, fx = py[m] - i, px[m] - j
    out[m] = (mask[i, j] * (1 - fx) + mask[i, j + 1] * fx) * (1 - fy) + (mask[i + 1, j] * (1 - fx) + mask[i + 1, j + 1] * fx) * fy; return out

def icon(kind, n=256):
    """team marks. A: hexagon with a double chevron.  B: ring with a split bar and centre dot."""
    y, x = np.meshgrid(np.linspace(1, -1, n), np.linspace(-1, 1, n), indexing='ij'); s = lambda d: np.clip(.5 - d * n * .25, 0, 1)
    if kind == 'A':
        hx = np.maximum(np.abs(x) * .866 + np.abs(y) * .5, np.abs(y)); ring = s(np.abs(hx - .84) - .055); ch = lambda o: s(np.maximum(np.abs(y - o + .62 * np.abs(x)) - .115, np.abs(x) - .50)); return np.maximum(ring, np.maximum(ch(.42), ch(-.02))).astype(np.float32)
    r = np.hypot(x, y); ring = s(np.abs(r - .80) - .085); bar = s(np.maximum(np.abs(y) - .10, np.maximum(np.abs(x) - .56, .26 - np.abs(x)))); dot = s(r - .15); return np.maximum(ring, np.maximum(bar, dot)).astype(np.float32)
