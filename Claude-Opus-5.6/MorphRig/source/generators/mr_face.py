"""MORPHRIG - facial shapes: morph deltas computed from the lid / lip ring topology, plus pose tables
(visemes, expression presets) that are shared by the Blender drivers and the Unreal face controller."""
import json, os
import numpy as np
from mr_sdf import *
import mr_head_sculpt as HS, mr_skeleton as SK, mr_head as H
from mr_topo import subdivide, lap_matrix, smooth

E = HS.EYE_C; R = HS.EYE_R; CORNER = np.array([2.36, .62, -7.05]); JAW_P = np.array([0, -6.6, -2.6])
SIDED = ['blink', 'blink_mid', 'squint', 'eye_wide', 'lid_down', 'lid_up', 'brow_down', 'brow_up', 'brow_inner', 'cheek_raise', 'nose_wrinkle', 'smile', 'frown', 'mouth_wide', 'upper_up', 'lower_down', 'dimple']
CENTER = ['pucker', 'funnel', 'lips_press', 'lower_tuck', 'lip_seal', 'cheek_puff', 'chin_raise', 'mouth_left', 'mouth_right']
SHAPES = [f'{n}_{s}' for n in SIDED for s in 'lr'] + CENTER
SEAL_DEG = 10.0                                    # lip_seal = 1 closes the lips at this jaw angle
JAW_MAX = 26.0                                     # degrees at jaw = 1

def g(P, c, s): return gauss(P, c, s)

class Face:
    def __init__(s, V, tags, jaw):
        """V: cage vertices, head local, tags: ring tags (suffix _l/_r), jaw: jaw weight per vertex"""
        s.V = V; s.t = tags; s.jaw = jaw; s.n = len(V); s.right = V[:, 0] < -1e-6; s.X = V.copy(); s.X[s.right, 0] *= -1
        s.skin = np.ones(s.n, bool)
        for q in 'lr': s.skin[tags[f'eye7_{q}']] = False
        for k in range(7, 11):
            for q in 'lr': s.skin[tags[f'lip{k}_{q}']] = False
        s.lipring = {k: (np.array(tags[f'lip{k}_l']), np.array(tags[f'lip{k}_r'])) for k in range(0, 11)}
    # ---- lids: rotate rings about the eyeball centre --------------------------------------------------
    def lid(s, up=0.0, lo=0.0, mid=False, lag=0.0):
        """up / lo: rim motion as a fraction of the way to the closing line (1 = closed). negative = open wider"""
        def solve(up, lo):
            D = np.zeros((s.n, 3)); k = np.arange(20); a, b, r = H.RIM.T; bu, bl = HS.B_UP(a), HS.B_LO(a); bc = .16 * bu + .84 * bl; dl = np.zeros(20); dl[1:10] = (bc - bu)[1:10] * up * 1.03; dl[11:20] = (bc - bl)[11:20] * lo * 1.03
            s.rim_db = dl; w = {1: .10, 2: .34, 3: .66, 4: .92, 5: 1.0, 6: 1.0, 7: 1.0} if up >= 0 else {1: .25, 2: .62, 3: .85, 4: 1, 5: 1, 6: 1, 7: 1}
            wl = {1: .10, 2: .30, 3: .60, 4: .85, 5: 1, 6: 1, 7: 1}
            for ring in range(1, 8):
                ids = np.array(s.t[f'eye{ring}_l']); q = s.V[ids] - E; ws = np.where(k < 10, w[ring], wl[ring]); an = dl * ws; ax = np.array([1.0, 0, 0]); c, sn = np.cos(an), np.sin(an)
                # rotation about the lateral axis through the eyeball centre (y forward, z up)
                q2 = np.stack([q[:, 0], q[:, 1] * c - q[:, 2] * sn, q[:, 1] * sn + q[:, 2] * c], 1); D[ids] = q2 - q
            return D
        if not mid: return solve(up, lo)
        return solve(up * .5, lo * .5) - .5 * solve(up, lo)
    def field(s, *terms):
        """sum of (centre, sigma, displacement) gaussians on the mirrored coordinates"""
        D = np.zeros((s.n, 3))
        for c, sg, d in terms: D += g(s.X, c, sg)[:, None] * np.asarray(d, float)
        D[~s.skin] = 0; return D
    def lips(s, fn, spread=(1.0, .92, .78, .55, .26, .08)):
        """fn(t, upper) -> displacement for the contact line; t = 0 centre .. 1 corner. Outer rings follow with `spread` (ring 6 -> 1)"""
        D = np.zeros((s.n, 3)); idx = np.arange(17); up = idx <= 8; t = np.where(up, H.MK[np.minimum(idx, 8)], H.MK[np.minimum(16 - idx, 8)])
        d = np.array([fn(tt, u) for tt, u in zip(t, up)]); cor = np.where(idx == 8)[0]
        for ring, w in list(zip((6, 5, 4, 3, 2, 1), spread)) + [(7, 1.0), (8, .55), (9, .25)]:
            for ids in s.lipring[ring]: D[ids] = d * w
        return D
    def side(s, D, q):
        """D authored for the left side on mirrored coords -> only one side (soft in the middle)"""
        x = s.V[:, 0]; 
        if q == 'l': return D * smoothstep(-.7, .7, x)[:, None]
        return D * np.array([-1, 1, 1]) * smoothstep(.7, -.7, x)[:, None]
    def both(s, D): return D * np.where(s.right, -1, 1)[:, None] ** np.array([1, 0, 0])
    def mir_lid(s, D, q):
        if q == 'l': return D
        out = np.zeros_like(D)
        for ring in range(1, 8): out[s.t[f'eye{ring}_r']] = D[s.t[f'eye{ring}_l']] * [-1, 1, 1]
        return out
    # ---- library --------------------------------------------------------------------------------------
    def build(s):
        L = {}; F = s.field; C = CORNER; r = {}
        lid = dict(blink=dict(up=1, lo=1), blink_mid=dict(up=1, lo=1, mid=True), eye_wide=dict(up=-.34, lo=-.18), lid_down=dict(up=.46, lo=-.30), lid_up=dict(up=-.26, lo=.22), squint=dict(up=.16, lo=1.45))
        s.rims = {}
        for n, k in lid.items(): L[n] = s.lid(**k); s.rims[n] = (k, s.rim_db.copy())
        ext = {}
        ext['blink'] = F(((3.3, .9, 1.25), (1.6, 1.2, .5), (0, 0, -.12)), ((3.4, .7, -1.35), (1.6, 1.2, .5), (0, 0, .06)))
        ext['squint'] = F(((3.6, .7, -1.5), (1.7, 1.4, .75), (0, .10, .30)), ((5.0, -.6, -.6), (.8, 1.2, 1.0), (-.12, 0, .08)), ((3.2, 1.1, 1.7), (1.6, 1.3, .5), (0, 0, -.12)))
        ext['eye_wide'] = F(((3.3, .9, 1.4), (1.7, 1.3, .6), (0, 0, .16)))
        ext['lid_down'] = F(((3.3, .9, 1.25), (1.6, 1.2, .5), (0, 0, -.08))); ext['lid_up'] = F(((3.3, .9, 1.3), (1.6, 1.2, .5), (0, 0, .08)))
        L['brow_down'] = F(((1.5, 1.7, 2.1), (1.15, 1.5, .85), (-.20, .10, -.52)), ((3.7, 1.0, 2.5), (1.6, 1.6, .85), (-.05, .04, -.36)), ((2.8, .9, 1.25), (1.5, 1.2, .45), (0, .05, -.22)), ((2.4, 1.3, 4.3), (2.4, 1.6, 1.3), (0, 0, -.16)))
        L['brow_up'] = F(((4.3, .7, 2.5), (1.55, 1.6, 1.0), (.03, -.02, .78)), ((2.6, 1.4, 2.6), (1.3, 1.5, .9), (0, 0, .42)), ((3.6, 1.0, 4.6), (2.4, 1.8, 1.5), (0, 0, .36)), ((3.8, .6, 1.35), (1.5, 1.2, .5), (0, 0, .24)))
        L['brow_inner'] = F(((1.0, 1.7, 2.4), (1.05, 1.5, 1.0), (-.06, .02, .80)), ((2.3, 1.4, 2.4), (.9, 1.5, .8), (-.05, 0, .30)), ((1.0, 1.6, 4.6), (1.6, 1.6, 1.4), (0, 0, .34)), ((1.9, 1.0, 1.3), (.8, 1.2, .5), (0, 0, .18)))
        L['cheek_raise'] = F(((3.8, .5, -2.4), (1.5, 1.7, 1.2), (.04, .20, .42)), ((3.6, .7, -1.45), (1.5, 1.3, .55), (0, .05, .26)), ((4.9, -.4, -1.0), (1.0, 1.4, .9), (-.06, .02, .14)))
        L['nose_wrinkle'] = F(((1.1, 2.0, -1.2), (.7, 1.0, 1.1), (0, .06, .34)), ((1.45, 1.8, -3.8), (.55, .9, .6), (.10, 0, .26)), ((1.2, 1.6, 1.4), (.9, 1.3, .7), (-.12, .06, -.30)), ((1.3, 1.9, -5.4), (.9, 1.2, .8), (0, .02, .22)))
        cr = smoothstep
        def smile(t, u): k = cr(.10, 1.0, t); return np.array([.10 + .62 * k, -.10 * (1 - k) - .48 * k, (.04 if u else .00) + .80 * k ** 1.35])
        L['smile'] = s.lips(smile, (1, .96, .90, .78, .50, .20)) + F(((3.7, .5, -3.7), (1.35, 1.6, 1.25), (.18, .38, .62)), ((4.4, -.6, -5.6), (1.3, 1.6, 1.4), (.26, -.05, .30)), ((3.6, .7, -1.5), (1.4, 1.2, .5), (0, .04, .14))) * s.off_lip()
        def frown(t, u): k = cr(.25, 1.0, t); return np.array([.06 * k, -.10 * k, -.58 * k + (.05 * (1 - k) if not u else 0)])
        L['frown'] = s.lips(frown, (1, .96, .90, .76, .45, .15)) + F(((2.9, -.2, -8.6), (1.0, 1.4, .9), (0, .10, -.22)), ((3.2, .3, -6.0), (1.2, 1.4, 1.0), (0, 0, -.22))) * s.off_lip()
        def wide(t, u): k = cr(.05, 1.0, t); return np.array([.58 * k, -.38 * k - .06, (.05 if u else -.07) * (1 - k)])
        L['mouth_wide'] = s.lips(wide, (1, .97, .92, .80, .50, .18)) + F(((4.1, -.6, -6.6), (1.2, 1.6, 1.6), (.30, -.06, 0))) * s.off_lip()
        def dim(t, u): k = cr(.55, 1.0, t); return np.array([.22 * k, -.34 * k, .06 * k])
        L['dimple'] = s.lips(dim, (1, .95, .85, .65, .3, .1)) + F(((3.3, .1, -7.0), (.7, 1.2, .9), (.10, -.20, 0))) * s.off_lip()
        def uup(t, u): k = 1 - cr(.62, 1.0, t); return np.array([0, .04 * k, .52 * k * u])
        L['upper_up'] = s.lips(uup, (1, 1, .96, .80, .46, .20)) * s.upper() + F(((1.7, 1.5, -5.0), (.8, 1.2, .7), (.05, .03, .16))) * s.off_lip()
        def lod(t, u): k = 1 - cr(.62, 1.0, t); return np.array([0, .05 * k, -.56 * k * (not u)])
        L['lower_down'] = s.lips(lod, (1, 1, .96, .82, .50, .20)) * s.lower() + F(((1.2, 1.1, -8.7), (1.2, 1.2, .6), (0, .05, -.18))) * s.off_lip()
        for n in lid: L[n] = L[n] + ext.get(n, 0) * s.off_lid(n)
        out = {}
        for n in SIDED:
            for q in 'lr':
                if n in lid: out[f'{n}_{q}'] = s.mir_lid(s.lid(**lid[n]), q) + (s.side(ext[n] * s.off_lid(n), q) if n in ext else 0)
                else: out[f'{n}_{q}'] = s.side(L[n], q)
        # ---- centred shapes
        def puck(t, u): k = cr(0, 1.0, t); return np.array([-1.02 * k ** .9, .62 - .02 * k + .40 * k, (-.05 if u else .06) * (1 - k)])
        out['pucker'] = s.both(s.lips(puck, (.92, 1.0, 1.04, .92, .58, .24)) + F(((3.6, .2, -6.9), (1.2, 1.6, 1.6), (-.38, .16, 0))) * s.off_lip())
        def funn(t, u): k = cr(0, 1.0, t); a = 1 - k ** 2; return np.array([-.70 * k, .55 * a + .42 * k, (.42 if u else -.46) * a])
        out['funnel'] = s.both(s.lips(funn, (1.0, 1.06, 1.05, .86, .52, .22)) + F(((3.6, .2, -6.9), (1.2, 1.6, 1.8), (-.28, .12, 0))) * s.off_lip())
        def press(t, u): a = 1 - .55 * cr(.4, 1, t); return np.array([0, -.20 * a, (-.03 if u else .03)])
        D = s.lips(press, (1, 1.0, .85, .35, .08, 0)); 
        for ring, w in ((5, .10), (4, .20), (3, .11)):
            sg = np.where(np.arange(17) < 8, -1, 1) * (np.arange(17) != 8)
            for ids in s.lipring[ring]: D[ids, 2] += sg * w
        out['lips_press'] = s.both(D)
        def tuck(t, u): a = 1 - cr(.55, 1, t); return np.array([0, (-.02 if u else -.40) * a, (.12 if u else .26) * a])
        D = s.lips(tuck, (1, 1, .92, .74, .44, .16)); out['lower_tuck'] = s.both(D)
        # lip seal: exact inverse of the weighted jaw rotation on the lower lip, shared with the upper lip
        th = np.radians(SEAL_DEG); q = s.V - JAW_P; rot = np.stack([q[:, 0], q[:, 1] * np.cos(th) + q[:, 2] * np.sin(th), -q[:, 1] * np.sin(th) + q[:, 2] * np.cos(th)], 1); disp = (rot - q) * s.jaw[:, None]; D = np.zeros((s.n, 3))
        for side_ in 'lr':
            c = np.array(s.t[f'lip6_{side_}']); lowd = disp[c][8:][::-1]                                              # displacement of the lower contact line, centre..corner order -> index 0..8 = upper order
            for ring, w in ((6, 1), (5, 1), (4, .96), (3, .84), (2, .52), (1, .2), (7, 1), (8, .6), (9, .3)):
                ids = np.array(s.t[f'lip{ring}_{side_}']); up_, lo_ = ids[:9], ids[8:][::-1]; D[lo_] = -.64 * lowd * w; D[up_] = .36 * lowd * w; 
                D[ids[8]] = -.14 * disp[c[8]] * w
        out['lip_seal'] = D
        out['cheek_puff'] = s.both(F(((4.3, -.2, -6.2), (1.5, 1.8, 1.7), (.55, .38, 0)), ((1.2, 1.7, -5.5), (1.4, 1.2, .8), (.0, .18, 0))) * s.off_lip(.5))
        out['chin_raise'] = s.both(F(((0, 1.2, -9.8), (1.5, 1.4, 1.1), (0, .10, .36)), ((0, 1.6, -8.5), (1.6, 1.2, .6), (0, .12, .30))) + s.lips(lambda t, u: np.array([0, .05, .13 * (not u) + .06]), (1, 1, 1, .95, .8, .4)))
        sh = s.lips(lambda t, u: np.array([1.0, 0, 0]), (1, 1, 1, .95, .72, .35)); full = np.zeros((s.n, 3)); full += sh; 
        full += F(((3.4, .2, -7.2), (1.4, 1.6, 1.6), (.5, 0, 0)), ((0, 1.4, -8.8), (1.6, 1.2, .8), (.4, 0, 0)), ((0, 1.8, -5.4), (1.0, 1.0, .6), (.35, 0, 0))) * s.off_lip(); out['mouth_left'] = full * .55; out['mouth_right'] = -full * .55
        # light smoothing of the skin part keeps the folds soft
        ev, deg = s.lapl
        for n in out:
            if n.startswith(('blink', 'lid', 'eye_wide')): continue
            m = s.skin.astype(float) * .5; 
            for ring in (3, 4, 5, 6): 
                for q in 'lr': m[s.t[f'lip{ring}_{q}']] = 0
            out[n] = smooth(out[n], ev, deg, 1.0, 2, m)
        assert set(out) == set(SHAPES), set(SHAPES) ^ set(out); return out
    def off_lip(s, v=0.0):
        w = np.ones(s.n); 
        for ring, k in ((3, v), (4, v), (5, v), (6, v), (2, .25), (1, .7), (7, 0), (8, 0), (9, 0), (10, 0)):
            for q in 'lr': w[s.t[f'lip{ring}_{q}']] = k
        return w[:, None]
    def off_lid(s, n):
        w = np.ones(s.n)
        for ring, k in ((2, .7), (3, .35), (4, .1), (5, 0), (6, 0), (7, 0)):
            for q in 'lr': w[s.t[f'eye{ring}_{q}']] = k
        return w[:, None]
    def upper(s):
        w = np.ones(s.n)
        for ring in range(1, 10):
            for q in 'lr': w[np.array(s.t[f'lip{ring}_{q}'])[9:]] = 0
        return w[:, None]
    def lower(s):
        w = np.ones(s.n)
        for ring in range(1, 10):
            for q in 'lr': w[np.array(s.t[f'lip{ring}_{q}'])[:8]] = 0
        return w[:, None]

def lash_delta(face, name, V, drv, side):
    """lash strip vertices follow the lid rim rotation"""
    if name[-2:] not in ('_l', '_r'): return None
    base, q = name[:-2], name[-1]
    if base not in face.rims or q != side: return None
    k, _ = face.rims[base]; sg = 1 if side == 'l' else -1; P = V * [sg, 1, 1] - E
    def rot(up, lo): face.lid(up, lo); db = face.rim_db; i = np.floor(drv).astype(int) % 20; f = drv - np.floor(drv); a = db[i] * (1 - f) + db[(i + 1) % 20] * f; c, s = np.cos(a), np.sin(a); return np.stack([P[:, 0], P[:, 1] * c - P[:, 2] * s, P[:, 1] * s + P[:, 2] * c], 1) - P
    d = rot(k['up'] * .5, k['lo'] * .5) - .5 * rot(k['up'], k['lo']) if k.get('mid') else rot(k['up'], k['lo']); return d * [sg, 1, 1]

# =================================================================== pose tables (shared with Unreal through face_map.json)
def LR(**k): return {f'{n}_{s}': v for n, v in k.items() for s in 'lr'}
VISEMES = {   # extra keys: jaw (0..1), tongue_up, tongue_out, tongue_back
 'sil': {}, 'MBP': dict(jaw=.05, lips_press=.75, lip_seal=.13), 'FV': dict(jaw=.10, lower_tuck=.95, **LR(upper_up=.42)), 'AA': dict(jaw=.62, **LR(lower_down=.16, upper_up=.19)), 'AE': dict(jaw=.46, **LR(mouth_wide=.42, lower_down=.16, upper_up=.34)),
 'EE': dict(jaw=.14, **LR(mouth_wide=.72, lower_down=.19, upper_up=.39, smile=.12)), 'IH': dict(jaw=.24, **LR(mouth_wide=.36, lower_down=.14, upper_up=.25)), 'EH': dict(jaw=.36, **LR(mouth_wide=.30, lower_down=.15, upper_up=.25)), 'UH': dict(jaw=.34, **LR(lower_down=.12, upper_up=.12)),
 'OH': dict(jaw=.38, funnel=.44, pucker=.42), 'OO': dict(jaw=.16, pucker=.80, funnel=.28), 'W': dict(jaw=.10, pucker=.92, funnel=.12), 'R': dict(jaw=.16, funnel=.40, pucker=.30, tongue_back=.4, tongue_up=.3),
 'TH': dict(jaw=.20, tongue_up=.10, tongue_out=1.0, **LR(lower_down=.14, upper_up=.31)), 'L': dict(jaw=.26, tongue_up=.50, tongue_out=.30, **LR(lower_down=.14, upper_up=.28)), 'TDN': dict(jaw=.14, tongue_up=.40, tongue_out=.10, **LR(lower_down=.15, upper_up=.31, mouth_wide=.12)),
 'SZ': dict(jaw=.05, tongue_up=.30, **LR(mouth_wide=.32, lower_down=.19, upper_up=.42)), 'CHSH': dict(jaw=.08, funnel=.74, pucker=.18, tongue_up=.3), 'KG': dict(jaw=.22, tongue_back=.9, **LR(lower_down=.13, upper_up=.19))}
EXPRESSIONS = {
 'neutral': {}, 'joy': dict(jaw=.06, **LR(smile=.78, cheek_raise=.62, squint=.30, brow_up=.16, upper_up=.24, dimple=.2)), 'anger': dict(lips_press=.35, chin_raise=.25, **LR(brow_down=1.0, squint=.42, nose_wrinkle=.55, frown=.30, upper_up=.12)),
 'concern': dict(chin_raise=.35, **LR(brow_inner=.95, brow_down=.15, frown=.55, squint=.12, lid_down=.12)), 'surprise': dict(jaw=.42, funnel=.18, **LR(brow_up=.95, brow_inner=.75, eye_wide=1.0)),
 'pain': dict(jaw=.16, brow_down_l=.95, brow_down_r=.8, brow_inner_l=.45, brow_inner_r=.45, blink_l=.52, blink_r=.62, squint_l=.75, squint_r=.8, nose_wrinkle_l=.75, nose_wrinkle_r=.8, mouth_wide_l=.62, mouth_wide_r=.7, upper_up_l=.45, upper_up_r=.5, lower_down_l=.45, lower_down_r=.4, cheek_raise_l=.5, cheek_raise_r=.55),
 'focus': dict(lips_press=.42, **LR(brow_down=.55, squint=.48, blink=.10), dimple_l=.10, dimple_r=.28)}

def export_map(path):
    json.dump(dict(note='shared by Blender drivers and the Unreal face controller; jaw in units of JAW_MAX degrees about the lateral axis', shapes=SHAPES, jaw_max_deg=JAW_MAX, seal_deg=SEAL_DEG, blink_corrective='blink_mid = 4*c*(1-c), c = clamp(blink + 0.46*lid_down, 0, 1)', tongue=dict(up_deg=[14, 20, 22], out_cm=1.15, back_cm=1.1), visemes=VISEMES, expressions=EXPRESSIONS), open(path, 'w'), indent=1)

def fine_loop(ids, info, closed):
    """LOD0 vertex ids of a cage ring: original vertices interleaved with the edge points"""
    if '_emap' not in info: info['_emap'] = {tuple(sorted((int(a), int(b)))): i for i, (a, b) in enumerate(info['edges'])}
    out = []; n = len(ids)
    for i in range(n if closed else n - 1): out += [int(ids[i]), info['n'] + info['_emap'][tuple(sorted((int(ids[i]), int(ids[(i + 1) % n]))))]]
    return out if closed else out + [int(ids[-1])]

def close_lids(D, V, tags, info):
    """make blink = 1 (and the half-way corrective) meet exactly at LOD0 with a small overlap"""
    for q, sg in (('l', 1), ('r', -1)):
        loops = {k: np.array(fine_loop(tags[f'eye{k}_{q}'], info, True)) for k in (3, 4, 5, 6, 7)}; name = f'blink_{q}'
        el = lambda P: np.arctan2(P[:, 2], np.hypot(P[:, 0], P[:, 1])); loc = lambda P: P * [sg, 1, 1] - E
        rim = loops[6]; p = loc(V[rim] + D[name][rim]); up = np.arange(1, 20); lo = 40 - up; a = np.arctan2(p[:, 0], p[:, 1]); b = el(p); o = np.argsort(a[lo]); blow = np.interp(a[up], a[lo][o], b[lo][o]); mid = .5 * (b[up] + blow); w = np.sin(np.pi * up / 20) ** .35
        need = np.zeros(40); need[up] = (mid - b[up]) - .012 * w; need[lo] = (mid - blow) + .012 * w
        for k, f in ((6, 1.0), (7, 1.0), (5, 1.0), (4, .72), (3, .35)):
            i = loops[k]; P = loc(V[i] + D[name][i]); c, s_ = np.cos(need * f), np.sin(need * f); r = np.linalg.norm(P, axis=1, keepdims=True); hv = np.stack([P[:, 0], P[:, 1], np.zeros(40)], 1); hv /= np.maximum(np.linalg.norm(hv, axis=1, keepdims=True), 1e-9); e2 = el(P) + need * f; Q = r * (hv * np.cos(e2)[:, None] + np.array([0, 0, 1.0]) * np.sin(e2)[:, None]); D[name][i] += (Q - P) * [sg, 1, 1]
        # half-way corrective: at 0.5 every lid vertex keeps the mean radius of its two end positions
        for k in (3, 4, 5, 6, 7):
            i = loops[k]; P0 = loc(V[i]); P1 = loc(V[i] + D[name][i]); m = .5 * (P0 + P1); r = .5 * (np.linalg.norm(P0, axis=1) + np.linalg.norm(P1, axis=1)) + (.03 if k > 3 else .015); D[f'blink_mid_{q}'][i] = (m * (r / np.maximum(np.linalg.norm(m, axis=1), 1e-9))[:, None] - m) * [sg, 1, 1]

def compute(part):
    """part: entry of parts.pkl for the head. returns {shape: (n_lod0,3) delta in cm} and the Face object"""
    ex = part['extra']; V = np.asarray(ex['cageV']); f = Face(V, ex['tags'], ex['jaw']); f.lapl = lap_matrix(ex['cageF'], len(V)); D = f.build(); out = {}
    for n, d in D.items(): out[n] = subdivide(d, ex['cageF'])[0]
    V0 = np.asarray(part['lods'][0]['V']) - SK.HEAD_ORIGIN; close_lids(out, V0, ex['tags'], ex['info']); return out, f
