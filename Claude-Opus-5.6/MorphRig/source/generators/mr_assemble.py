"""MORPHRIG - gathers every authored part: geometry (3 LODs), material, skin weights.  numpy only.

Part.lod[i] = dict(V, F, UV(list per face) or None, W, tag(list per face))
materials: skin, eyes, hair, suit, armor
"""
import numpy as np, copy
import mr_skeleton as SK, mr_body as B, mr_hard as HD, mr_head as H, mr_head_sculpt as HS, mr_hair as HR, mr_extras as X, mr_weights as W, mr_body_sculpt as BS
from mr_topo import subdivide, orient, vnormals, tri_count
from mr_sdf import peval, project

class Part:
    def __init__(s, name, mat, cage, weights, subdiv=False, soft=True, side=1, dens=1.0, share=None, uv=None):
        s.name, s.mat, s.cage, s.W, s.subdiv, s.soft, s.side, s.dens, s.share, s.uv = name, mat, cage, weights, subdiv, soft, side, dens, share, uv
        s.extra = {}

def flip_cage(C):
    D = copy.copy(C); D.v = [np.asarray(p) * [-1, 1, 1] for p in C.v]; D.f = [tuple(q[::-1]) for q in C.f]; D.ftag = list(C.ftag); D.flipped = True; return D

def rigid(n, bone): return W.pack({bone: np.ones(n)}, n)

def build(verbose=True):
    parts = []; P = lambda *a, **k: parts.append(Part(*a, **k)) or parts[-1]
    # ---------------------------------------------------------------- suit
    t = B.PARTS['torso'](); Vt = np.array(t.v); slv = np.zeros(len(Vt), bool); slv[[i for r in t.sleeve_rings for i in r]] = True; Wt = W.pack(W.torso(Vt, slv), len(Vt)); P('torso', 'suit', t, Wt, True)
    tr = B.PARTS['trousers'](); Vr = np.array(tr.v); Wr = W.pack(W.leg(Vr), len(Vr)); P('trousers', 'suit', tr, Wr, True)
    b = B.PARTS['boot'](); Vb = np.array(b.v); Wb = W.pack(W.boot(Vb), len(Vb)); s = B.PARTS['sole'](); Vs = np.array(s.v); Ws = W.pack(W.boot(Vs), len(Vs))
    P('boot_l', 'suit', b, Wb, True, dens=.95); P('boot_r', 'suit', flip_cage(b), W.mirror_matrix(Wb), True, side=-1, share='boot_l')
    P('sole_l', 'suit', s, Ws, True, dens=.8); P('sole_r', 'suit', flip_cage(s), W.mirror_matrix(Ws), True, side=-1, share='sole_l')
    def soft_on(name, C, ref, dens=1.0, side=1, mat='suit', share=None):
        orient(C); V = np.array(C.v); return P(name, mat, C, W.nearest(V, ref[0], ref[1]), False, side=side, dens=dens, share=share)
    suitref = (Vt, Wt); legref = (Vr, Wr); bootref = (Vb, Wb)
    h = X.harness(); orient(h); Vh = np.array(h.v); Wh = W.nearest(Vh, *suitref)
    rows = [i for i, r in enumerate(h.ftag) if r == 'adjuster']; comp = {}
    for c in h.components:
        if h.ftag[c[0]] == 'adjuster': ids = sorted({i for f in c for i in h.f[f]}); Wh[ids] = Wh[ids].mean(0)
    P('harness', 'suit', h, Wh, False)
    C = HD.belt(); orient(C); P('belt', 'suit', C, rigid(len(C.v), 'pelvis'), False)
    C = HD.pouches(); orient(C); P('pouches', 'suit', C, rigid(len(C.v), 'pelvis'), False)
    for n, ref in (('knee_strap', legref), ('boot_straps', bootref)):
        C = getattr(HD, n)(); p = soft_on(n + '_l', C, ref, dens=.8); P(n + '_r', 'suit', flip_cage(C), W.mirror_matrix(p.W), False, side=-1, share=n + '_l')
    C = HD.thigh_rig(); orient(C); V = np.array(C.v); w = W.nearest(V, *legref); ids = sorted({i for q, g in zip(C.f, C.ftag) if g.startswith('case') for i in q}); w[ids] = w[ids].mean(0); P('thigh_rig', 'suit', flip_cage(C), W.mirror_matrix(w), False, side=-1)
    C = HD.strap(); orient(C); V = np.array(C.v); P('strap', 'suit', C, W.pack(W.along(V, SK.STRAP_CHAIN, ['strap_01', 'strap_02', 'strap_03']), len(V)), False)
    # ---------------------------------------------------------------- armour + cyber arm + props
    def hard(name, C, bone, side=1, dens=1.0, share=None):
        orient(C); C2 = C if side > 0 else flip_cage(C); w = rigid(len(C.v), bone) if isinstance(bone, str) else np.tile(bone, (len(C.v), 1)); return P(name, 'armor', C2, w, False, soft=False, side=side, dens=dens, share=share)
    near = lambda p: W.nearest(np.array([p], float), *suitref, k=6)[0]
    hard('cyber_upper', HD.cyber_upper(), 'upperarm_r', -1); hard('cyber_fore', HD.cyber_fore(), 'lowerarm_r', -1); hard('cyber_wrist', HD.cyber_wrist(), 'lowerarm_twist_02_r', -1); hard('cyber_hand', HD.cyber_hand(), 'hand_r', -1)
    for f in ('thumb', 'index', 'middle', 'ring', 'pinky'):
        for i, C in enumerate(HD.cyber_finger(f)): hard(f'cyber_{f}_{i+1}', C, f'{f}_0{i+1}_r', -1, dens=.9)
    hard('emitter', HD.emitter(), 'emitter_r', -1); hard('cell', HD.cell(), 'cell', -1); hard('blade_housing', HD.blade_housing(), 'lowerarm_r', -1); hard('blade_1', HD.blade_1(), 'blade_01_r', -1); hard('blade_2', HD.blade_2(), 'blade_02_r', -1)
    hard('pauldron', HD.pauldron(), 'pauldron_r', -1); hard('chest_plate', HD.chest_plate(), near((7.5, 11, 134))); hard('back_unit', HD.back_unit(), near((0, -13, 134)))
    C = HD.knee_guard(); hard('knee_guard_l', C, 'knee_corr_l'); hard('knee_guard_r', HD.knee_guard(), 'knee_corr_r', -1, share='knee_guard_l')
    C = HD.shin_guard(); hard('shin_guard_l', C, 'calf_twist_01_l'); hard('shin_guard_r', HD.shin_guard(), 'calf_twist_01_r', -1, share='shin_guard_l')
    hard('beacon_dock', HD.beacon_dock(), 'pelvis', dens=.8); hard('beacon', HD.beacon(), 'beacon'); hard('comm', HD.ear_comm(), 'head', dens=1.0)
    # ---------------------------------------------------------------- skin
    a = B.PARTS['arm_l'](); Va = np.array(a.v); tg = {f: a.tags['finger_' + f] for f in ('thumb', 'index', 'middle', 'ring', 'pinky')}; P('arm_l', 'skin', a, W.pack(W.arm(Va, tg), len(Va)), True, dens=.62)
    m = H.build(False); hp = H.refine; mV = np.array(m.v) + SK.HEAD_ORIGIN; wd, jaw = W.head(mV, m.f, m.tags); p = P('head', 'skin', m, W.pack(wd, len(mV)), True); p.extra['jaw'] = jaw
    # seams of the head: back centre line, mouth bag, ears, scalp
    G = m.half_grid; mm = m.mirror; from mr_body import seam_line; m.seams = set(); NCc = H.NC
    seam_line(m, [m.tags['pole_l'][0]] + [G[r, NCc] for r in range(1, H.NR + 1)])
    for mp in (lambda i: i, lambda i: int(mm[i])):                      # face mask | scalp | neck islands
        seam_line(m, [mp(G[5, c]) for c in range(0, 14)]); seam_line(m, [mp(G[r, 13]) for r in range(5, 10)]); seam_line(m, [mp(G[r, 13]) for r in range(17, 28)]); seam_line(m, [mp(G[27, c]) for c in range(0, NCc + 1)])
        seam_line(m, [mp(G[r, 13]) for r in range(9, 18)])
    for sfx, mp in (('_l', lambda i: i), ('_r', lambda i: mm[i])):
        seam_line(m, m.tags['lip7' + sfx]); e0 = m.tags['ear1' + sfx]; seam_line(m, e0 + [e0[0]]); e5 = m.tags['ear4' + sfx]
        for k in range(1, 4): seam_line(m, [m.tags[f'ear{k}' + sfx][11], m.tags[f'ear{k+1}' + sfx][11]])
        nn = m.tags['nostril1' + sfx]; seam_line(m, nn + [nn[0]])
        lb = [m.tags[f'lip{k}' + sfx][8] for k in range(7, 11)]; seam_line(m, lb); e8 = m.tags['eye6' + sfx]; seam_line(m, e8 + [e8[0]])
    hb = lambda C: [np.asarray(q, float) + SK.HEAD_ORIGIN for q in C.v]
    for nme, C, bone in (('teeth_u', X.teeth(True), 'head'), ('teeth_d', X.teeth(False), 'jaw'), ('gum_u', X.gums(True), 'head'), ('gum_d', X.gums(False), 'jaw')): C.v = hb(C); orient(C); P(nme, 'skin', C, rigid(len(C.v), bone), False, dens=.5)
    C = X.tongue(); C.v = hb(C); orient(C); V = np.array(C.v); wt = W.along(V, [SK.BONES['tongue_01']['head'], SK.BONES['tongue_02']['head'], SK.BONES['tongue_03']['head'], SK.BONES['tongue_03']['tail']], ['tongue_01', 'tongue_02', 'tongue_03'], .6); P('tongue', 'skin', C, W.pack(wt, len(V)), True, dens=.5)
    # ---------------------------------------------------------------- eyes, hair, lashes
    C = X.eyeball(); C.v = hb(C); u = C.uv; f0 = [tuple(q) for q in C.f]; orient(C); u = [a_ if q == r else a_[::-1] for a_, q, r in zip(u, f0, C.f)]
    P('eye_l', 'eyes', C, rigid(len(C.v), 'eye_l'), False, uv=u); D = flip_cage(C); P('eye_r', 'eyes', D, rigid(len(C.v), 'eye_r'), False, side=-1, uv=[a_[::-1] for a_ in u])
    C = HR.build(); C.v = hb(C); V = np.array(C.v); w = rigid(len(V), 'head')
    for ids, fl in C.strips:
        if fl > 0:
            L = ids.shape[0]; t_ = np.repeat(np.linspace(0, 1, L)[:, None], ids.shape[1], 1); c0 = smoothst(.20, .42, t_); c1 = smoothst(.42, .68, t_); c2 = smoothst(.66, .90, t_)
            i = ids.ravel(); w[i] = 0; w[i, W.BI['head']] = (1 - c0).ravel(); w[i, W.BI['hair_01']] = (c0 - c1).ravel(); w[i, W.BI['hair_02']] = (c1 - c2).ravel(); w[i, W.BI['hair_03']] = c2.ravel()
    # calibrate: the neutral character measures exactly SK.HEIGHT from the soles to the top of the hair
    V = np.array(C.v); z0 = SK.HEAD_ORIGIN[2] + 10.6; top = V[:, 2].max(); V[:, 2] = np.where(V[:, 2] > z0, z0 + (V[:, 2] - z0) * (SK.HEIGHT - z0) / (top - z0), V[:, 2]); C.v = [q for q in V]
    p = P('hair', 'hair', C, w, False, uv=C.uv); p.extra['strips'] = C.strips
    for sfx, sg in (('_l', 1), ('_r', -1)):
        k = np.array([sg, 1, 1]); Vm = np.array(m.v); ro, ri = Vm[m.tags['eye5' + sfx]] * k, Vm[m.tags['eye6' + sfx]] * k; C = HR.lashes(ro, ri, HS.EYE_C); drv, uv = C.drv, C.uv
        if sg < 0: C = flip_cage(C); uv = [q[::-1] for q in uv]
        C.v = [np.asarray(q) + SK.HEAD_ORIGIN for q in C.v]; p = P('lash' + sfx, 'hair', C, rigid(len(C.v), 'head'), False, side=sg, uv=uv); p.extra['drv'] = drv
    if verbose: print('parts', len(parts), 'cage tris', sum(tri_count(p.cage.f) for p in parts), 'LOD0 tris', sum(tri_count(p.cage.f) if not p.subdiv else 2 * sum(len(q) for q in p.cage.f) for p in parts))
    return parts

def smoothst(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)

def fine(part):
    """LOD0 arrays for a sub-divided part, re-fitted to the sculpt. returns V,F,W,info"""
    C = part.cage; V, F = C.arrays()
    if not part.subdiv: return V, F, part.W, None
    V2, F2, _, info = subdivide(V, F); W2, _, _, _ = subdivide(part.W, F); side = np.array([part.side, 1, 1.0]); ftag = [t for q, t in zip(F, C.ftag) for _ in q]
    def refit(fn, regions, off=None, it=3, step=.12):
        nonlocal V2
        m = np.zeros(len(V2), bool)
        for q, t in zip(F2, ftag):
            if t in regions: m[list(q)] = True
        P = V2[m] * side; V2[m] = project(fn, P, it, maxstep=step, relax=.8) * side
    if part.name == 'head':
        hV, hF, tags, ft, info = H.refine(C); V2 = hV + SK.HEAD_ORIGIN; part.extra['tags0'] = tags
    elif part.name == 'arm_l':
        refit(BS.arm_sdf, ('arm',)); keep = V2.copy(); refit(B.palm_sdf, ('hand',)); 
        # do not disturb the finger bases / thumb root: blend by distance to finger rings
        for f in ('thumb', 'index', 'middle', 'ring', 'pinky'):
            fn = B.finger_sdf(f); s = np.zeros(len(V), bool); s[C.tags['finger_' + f]] = True; ev = info['edges']; ids = list(np.where(s)[0]) + list(info['n'] + np.where(s[ev].any(1))[0]) + [info['n'] + info['ne'] + i for i, q in enumerate(F) if any(s[j] for j in q)]
            V2[ids] = project(fn, V2[ids], 3, maxstep=.15, relax=.8)
    elif part.name.startswith('boot_') and not part.name.startswith('boot_s'):
        refit(BS.boot_sdf, ('boot',), it=2, step=.10); 
    elif part.name == 'trousers': refit(lambda P: np.maximum(BS.trouser_sdf(P), .1 - np.abs(P[:, 0])), ('trousers',), it=2, step=.25)
    return V2, F2, W.limit(W2), info

if __name__ == '__main__':
    import time; t = time.time(); ps = build(); print(round(time.time() - t, 1), 's'); t = time.time(); tot = {}
    for p in ps:
        V, F, w, _ = fine(p); tot[p.mat] = tot.get(p.mat, 0) + tri_count(F); assert np.allclose(w.sum(1), 1), p.name
    print(tot, sum(tot.values()), round(time.time() - t, 1), 's')
