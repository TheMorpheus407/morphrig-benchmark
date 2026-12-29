"""MORPHRIG - helpers shared by the clip modules."""
import math, copy
import numpy as np
from mr_anim import Clip, W, SW, CLIPS, FPS, swing_target
from mr_clips_loco import RELAX, READY, over, rz, rfoot, foot_at, ankle_of, loc_from_ankle, herm, interp, heelp, ballp, HA, fit_height, foot_ankle, hip_pos
import mr_skeleton as SK

rad = math.radians
REST = {'l': np.array([SK.ANKLE[0], SK.ANKLE[1], 0.0]), 'r': np.array([-SK.ANKLE[0], SK.ANKLE[1], 0.0])}; SG = {'l': 1, 'r': -1}

def F(side, x, y, z=0, yaw=0, pitch=0, bend=None, lean=0, **k):
    """foot track value from ABSOLUTE floor position of the ankle projection; pitch about heel/ball keeps the contact point"""
    b = foot_at((x, y, z), yaw, pitch, SG[side]) if pitch else np.array([x, y, z], float); o = b - REST[side]; return dict(x=o[0], y=o[1], z=o[2], yaw=yaw, pitch=pitch, lean=lean, toe_bend=(max(pitch, 0) if bend is None else bend), **k)
def FA(side, ankle, yaw=0, pitch=0, bend=0, lean=0, **k):
    """free foot from the ankle joint position"""
    b = loc_from_ankle(np.array(ankle, float), yaw, pitch, SG[side]); o = b - REST[side]; return dict(x=o[0], y=o[1], z=o[2], yaw=yaw, pitch=pitch, lean=lean, toe_bend=bend, **k)
def FT(side, x, ankle_y, yaw=0, pitch=88, **k):
    """tucked toes: ball and toes flat on the floor, heel up by `pitch`, ankle above ankle_y"""
    b = foot_at((x, 0, 0), yaw, pitch, SG[side]); a = ankle_of(b, yaw, pitch, SG[side]); return F(side, x, ankle_y - a[1], 0, yaw, pitch, **k)
def fabs(base, side): d = base['foot_' + side]; p = REST[side] + [d.get('x', 0), d.get('y', 0), d.get('z', 0)]; return p[0], p[1], d.get('yaw', 0)
def FB(base, side, dx=0, dy=0, dz=0, dyaw=0, pitch=0, **k): x, y, w = fabs(base, side); return F(side, x + dx, y + dy, dz, w + dyaw, pitch, **k)

P0 = np.array(SK.BONES['pelvis']['head'], float)
def rotspec(v, yaw):
    if v[0] != 'w' or v[5] not in ('root', None): return v
    R = rz(yaw); q = lambda p: tuple(R @ np.array(p, float)); return ('w', q(v[1]), q(v[2]), q(v[3]), q(v[4]) if v[4] is not None else None, v[5])
def rotpose(b, yaw, about=(0, 0)):
    """whole pose turned left by yaw about the capsule axis"""
    R = rz(yaw); o = dict(b); c = b['cog']; p = np.array([c[0], c[1] + P0[1], c[2]]); q = R @ p; o['cog'] = (q[0], q[1] - P0[1], q[2], c[3], c[4], c[5] + yaw)
    for s in 'lr': d = dict(b['foot_' + s]); a = REST[s] + [d.get('x', 0), d.get('y', 0), d.get('z', 0)]; a = R @ a - REST[s]; d.update(x=a[0], y=a[1], z=a[2], yaw=d.get('yaw', 0) + yaw); o['foot_' + s] = d; o['arm_' + s] = rotspec(b['arm_' + s], yaw)
    return o
def addcog(b, dx=0, dy=0, dz=0): c = b['cog']; return over(b, cog=(c[0] + dx, c[1] + dy, c[2] + dz) + tuple(c[3:]))
def at(name, f):
    """pose dict of a densely keyed clip at a frame"""
    c = CLIPS[name]; o = {}
    for t, q in c.tracks.items():
        k = min(q, key=lambda e: abs(e[0] - f)); o[t] = k[1]
    return o
def flip(b):
    """left/right mirrored pose"""
    o = {}; m3 = lambda v: (v[0], -v[1], -v[2])
    for t, v in b.items():
        if t == 'cog' : o[t] = (-v[0], v[1], v[2], v[3], -v[4], -v[5])
        elif t in ('pelvis', 'torso', 'chest', 'neck', 'head'): o[t] = m3(v)
        elif t == 'root': o[t] = (-v[0], v[1], v[2], -v[3])
        elif t == 'eyes': o[t] = (-v[0], v[1])
        elif t[-2:] in ('_l', '_r'):
            u = t[:-1] + ('r' if t[-1] == 'l' else 'l')
            if t.startswith('foot'): d = dict(v); d.update(x=-v.get('x', 0), yaw=-v.get('yaw', 0), lean=-v.get('lean', 0)); o[u] = d
            elif t.startswith('arm') and v[0] == 'w': m = lambda p: (-p[0], p[1], p[2]); o[u] = ('w', m(v[1]), m(v[2]), m(v[3]), m(v[4]) if v[4] is not None else None, v[5])
            else: o[u] = v
        else: o[t] = v
    return o
def flip_clip(src, name, entry=None, **kw):
    a = CLIPS[src]; c = Clip(name, a.n, a.form, base=None, end=None, layer=a.layer, root=a.root, speed=a.speed, entry=a.entry, exit_=a.exit, interrupt=a.interrupt, group=a.group, **kw); a2 = copy.deepcopy(a).finish()
    for t, q in a2.tracks.items():
        for f, v, e in q:
            for u, w in flip({t: v}).items(): c.k(f, e, **{u: w})
    for e in a.events: d = dict(e); n = d.pop('name'); f = d.pop('frame'); n = n[:-2] + ('_r' if n.endswith('_l') else '_l') if n[-2:] in ('_l', '_r') else n; c.ev(f, n, **d)
    c.contacts = {'l': list(a.contacts['r']), 'r': list(a.contacts['l'])}; c.notes = copy.deepcopy(a.notes); return c

def travel_foot(c, side, plan, dist, n):
    """dense foot keys for in-place clips whose capsule travels `dist(f)` (vector x,y) : plan = list of
    ('plant', f0, f1, (x,y) position relative to the capsule at f0, yaw, pitch_fn|None) and ('fly', f0, f1, lift, kick_pitch)."""
    sg = SG[side]; out = {}; st = []
    for p in plan:
        if p[0] == 'plant':
            _, f0, f1, pos, yaw, pf = p; q0 = np.array(dist(f0))
            for f in range(int(f0), int(f1) + 1):
                d = np.array(dist(f)) - q0; pt = pf(f) if pf else 0.0; w = yaw(f) if callable(yaw) else yaw; b = np.array([pos[0] - d[0], pos[1] - d[1], 0.0]); loc = foot_at(b, w, pt, sg); out[f] = (loc, w, pt, max(pt, 0))
            c.plant(side, f0, f1)
    for p in plan:
        if p[0] == 'fly':
            _, f0, f1, lift, kick = p; L0, w0, p0, b0 = out[int(f0)]; L1, w1, p1, b1 = out[int(f1)]; A0, A1 = ankle_of(L0, w0, p0, sg), ankle_of(L1, w1, p1, sg); T = f1 - f0; v0 = -(np.array(dist(f0 + .5)) - np.array(dist(f0 - .5))) * T; v1 = -(np.array(dist(f1 + .5)) - np.array(dist(f1 - .5))) * T
            for f in range(int(f0) + 1, int(f1)):
                u = (f - f0) / T; A = herm(A0, A1, np.array([*v0, 0]) * .6, np.array([*v1, 0]) * .35, u); A[2] = A0[2] * (1 - u) + A1[2] * u + lift * math.sin(math.pi * u ** .85); pt = interp(u, [0, .35, .8, 1], [p0, kick, p1 * .8, p1]); w = w0 + (w1 - w0) * (3 * u * u - 2 * u ** 3); loc = loc_from_ankle(A, w, pt, sg); bd = b0 * (1 - u) ** 2 + b1 * u * u; low = min((loc + rfoot(sg, w, pt) @ q)[2] for q in (heelp(sg), ballp(sg) - [0, 0, SK.BALL[2]])); loc[2] += max(0, .6 - low); out[f] = (loc, w, pt, bd)
    for f in sorted(out): loc, w, pt, bd = out[f]; o = loc - REST[side]; c.k(f, **{'foot_' + side: dict(x=o[0], y=o[1], z=o[2], yaw=w, pitch=pt, toe_bend=bd)})

def dense_body(c, keys, n, lower=True):
    """interpolate cog / pelvis keys to every frame and lower the pelvis so that planted legs reach. keys: {track: [(f, value)]}"""
    from mr_sdf import Curve1D
    I = {t: Curve1D([k[0] for k in q], np.array([k[1] for k in q], float)) for t, q in keys.items()}; cog = [list(I['cog'](np.array([f]))[0]) for f in range(n + 1)]; pel = [tuple(I['pelvis'](np.array([f]))[0]) for f in range(n + 1)]
    def ft(s, f): q = c.tracks['foot_' + s]; return min(q, key=lambda e: abs(e[0] - f))[1]
    if lower:
        need = np.zeros(n + 1); LEG = np.linalg.norm(SK.KNEE - SK.HIP) + np.linalg.norm(SK.ANKLE - SK.KNEE)
        for f in range(n + 1):
            for s, sg in SG.items(): h = hip_pos(cog[f], pel[f], sg); a = foot_ankle(ft(s, f), sg); L = LEG * .993; hor = np.hypot(*(h - a)[:2]); need[f] = min(need[f], a[2] + math.sqrt(max(L * L - hor * hor, 1)) - h[2])
        for _ in range(2): q = np.pad(need, 1, mode='edge'); need = np.minimum(need, .25 * q[:-2] + .5 * q[1:-1] + .25 * q[2:])
        for f in range(n + 1): cog[f][2] += need[f]
    for f in range(n + 1): c.k(f, cog=tuple(cog[f]), pelvis=pel[f])
