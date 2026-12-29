"""MORPHRIG clips: stances, idles, locomotion."""
import math
import numpy as np
from mr_anim import Clip, W, SW, FPS
import mr_skeleton as SK

rad = math.radians
# ---------------------------------------------------------------------------- shared stances
RELAX = dict(cog=(-1.6, 0, -1.2, 0, 0, 0), pelvis=(1, -2.2, -4), torso=(2.5, 1.6, 3), chest=(0, 0, 0), neck=(2, 0, 0), head=(0, .6, 1), head_follow=1.0, clav_l=(0, 0), clav_r=(-1, 0), eyes=(0, 0), face={},
             arm_l=SW(3, 9, 16, 14, 8), arm_r=SW(4, 12, 24, 10, 6), fing_l='relax', fing_r='relax', foot_l=dict(x=2.0, y=3.5, yaw=9, knee=(2, 0, 0)), foot_r=dict(x=-1.0, y=-2.5, yaw=-7), blade=0.0)
READY = dict(cog=(-.5, 1.0, -8.5, 3, 0, -17), pelvis=(4, 0, 0), torso=(9, 0, 9), chest=(0, 0, 2), neck=(4, 0, 4), head=(-9, 0, 4), head_follow=1.0, clav_l=(1, 4), clav_r=(1, 2), eyes=(0, 0), face=dict(brow_down_l=.22, brow_down_r=.22, squint_l=.15, squint_r=.15),
             arm_l=W((17, 32, 117), (-.38, .72, .50), (-.75, -.25, -.45), (.75, -.35, -.75)), arm_r=W((-26, 21, 108), (.18, .88, .34), (.92, -.12, -.25), (-.55, -.55, -.75)), fing_l=(.15, .22, .30, .36, .42, .25, .15), fing_r='soft_fist',
             foot_l=dict(x=4.5, y=13, yaw=6, knee=(3, 0, 0)), foot_r=dict(x=-6.5, y=-16, yaw=-31, knee=(-5, 0, 0)), blade=0.0)
def over(base, **k): d = dict(base); d.update(k); return d

HA = SK.ANKLE[2]; _fy = math.radians(SK.FOOT_YAW)
def heelp(sg): return np.array([-sg * math.sin(_fy) * 7.4, -math.cos(_fy) * 7.4, 0.0])
def ballp(sg): return np.array([sg * (SK.BALL[0] - SK.ANKLE[0]), SK.BALL[1] - SK.ANKLE[1], SK.BALL[2]])
def rx(t): c, s = math.cos(rad(t)), math.sin(rad(t)); return np.array([[1, 0, 0], [0, c, s], [0, -s, c]])          # pitch forward (toe down) in (x left, y fwd, z up)
def rz(t): c, s = math.cos(rad(t)), math.sin(rad(t)); return np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]])            # turn left (towards +x)
def rfoot(sg, yaw, pitch): a = SK.FOOT_YAW * sg; return rz(yaw) @ rz(a) @ rx(pitch) @ rz(-a)

def foot_at(base, yaw, pitch, sg):
    """planted foot: base = flat control point, pitched about heel (<0) or ball (>0)"""
    p = heelp(sg) if pitch < 0 else ballp(sg); return np.asarray(base, float) + rz(yaw) @ p - rfoot(sg, yaw, pitch) @ p
def ankle_of(loc, yaw, pitch, sg): return loc + rfoot(sg, yaw, pitch) @ np.array([0, 0, HA])
def loc_from_ankle(a, yaw, pitch, sg): return a - rfoot(sg, yaw, pitch) @ np.array([0, 0, HA])
def herm(a, b, ma, mb, t): return a * (2 * t ** 3 - 3 * t ** 2 + 1) + ma * (t ** 3 - 2 * t ** 2 + t) + b * (-2 * t ** 3 + 3 * t ** 2) + mb * (t ** 3 - t ** 2)
def interp(t, xs, ys):
    """smooth monotone interpolation"""
    from mr_sdf import Curve1D
    return float(Curve1D(xs, ys)(np.array([t]))[0])

def eul(p, l, t):
    """Blender XYZ euler of a world aligned control, expressed in (left, forward, up)"""
    F = np.diag([1, -1, 1.0]); cx, sx, cy, sy, cz, sz = [f(rad(v)) for v in (p, l, t) for f in (math.cos, math.sin)]; X = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]); Y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]); Z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]); return F @ Z @ Y @ X @ F
P0, S1 = np.array(SK.BONES['pelvis']['head'], float), np.array(SK.BONES['spine_01']['head'], float)
def hip_pos(cog, pel, sg): return P0 + np.array(cog[:3]) + eul(*cog[3:]) @ ((S1 - P0) + eul(*pel) @ (SK.HIP * [sg, 1, 1] - S1))
LEG = np.linalg.norm(SK.KNEE - SK.HIP) + np.linalg.norm(SK.ANKLE - SK.KNEE)
def foot_ankle(d, sg):
    """ankle joint of a foot track value"""
    base = np.array([sg * SK.ANKLE[0], SK.ANKLE[1], 0]) + [d.get('x', 0), d.get('y', 0), d.get('z', 0)]; return base + eul(0, 0, d.get('yaw', 0)) @ eul(0, d.get('lean', 0), 0) @ rfoot(sg, 0, d.get('pitch', 0)) @ np.array([0, 0, HA])
def fit_height(cogs, pels, feet, planted, ext=.992, smooth=2):
    """lower the pelvis wherever a planted leg could not reach its foot (loop aware). returns corrected z list"""
    n = len(cogs); z = np.array([c[2] for c in cogs], float); need = np.zeros(n)
    for i in range(n):
        for s, sg in (('l', 1), ('r', -1)):
            h = hip_pos(cogs[i], pels[i], sg); a = foot_ankle(feet[s][i], sg); L = LEG * (ext if planted[s][i] else .998); hor = np.hypot(*(h - a)[:2]); v = math.sqrt(max(L * L - hor * hor, 1.0)); need[i] = min(need[i], a[2] + v - h[2])
    c = need[:-1].copy(); m = len(c); out = c.copy()
    for _ in range(smooth): out = np.minimum(out, .25 * np.roll(out, 1) + .5 * out + .25 * np.roll(out, -1))
    out = np.append(out, out[0]); return z + out

KIND = {
 'walk': dict(beta=.61, reach=.41, z0=4.2, bob=2.0, zl=.05, sway=2.4, yaw=7.0, list=4.0, lift=5.5, kick=(.30, 34), hs=17, to=42, lean=2.5, arm=23, el=(20, 16), ctr=7, step=5.6, k0=1.0, k1=.55),
 'run': dict(beta=.31, reach=.37, z0=7.0, bob=3.6, zl=.17, sway=1.5, yaw=9.0, list=4.0, lift=21, kick=(.34, 68), hs=5, to=46, lean=9, arm=36, el=(84, 16), ctr=13, step=4.4, k0=.95, k1=.70),
 'sprint': dict(beta=.225, reach=.36, z0=8.0, bob=3.4, zl=.12, sway=1.0, yaw=13.0, list=3.5, lift=32, kick=(.36, 92), hs=-6, to=52, lean=17, arm=58, el=(94, 12), ctr=20, step=3.4, k0=.9, k1=.85)}
HIPYAW = {0: 0, 45: 26, 90: 30, 135: -26, 180: 0, 225: 26, 270: -30, 315: -26}

def gait(name, deg, speed, n, kind, desc):
    """deg: travel direction relative to facing, 0 forward, 90 left, 180 back, 270 right"""
    K = KIND[kind]; T = n / FPS; d = np.array([math.sin(rad(deg)), math.cos(rad(deg)), 0]); perp = np.array([d[1], -d[0], 0]); a = d[1]; lat = abs(d[0]); vT = speed * T; beta = K['beta'] - (.02 if a < -.5 else 0); St = vT * beta; psi = HIPYAW[deg] * (1.0 if kind == 'walk' else 1.25); c = Clip(name, n, 'loop', base=RELAX, speed=speed, entry='locomotion', exit_='locomotion', desc=desc, group='locomotion', interrupt='any'); c.dense = True; c.notes['vel'] = tuple(d[:2] * speed)
    back = a < -.3; amp = 1 - .42 * lat - (.35 if back else 0)
    def st_pitch(ph):
        u = ph / beta; ab = abs(a) ** .7
        if not back: hs, to = -K['hs'] * ab - 2 * lat, K['to'] * (.55 + .45 * ab); return interp(u, [0, .13, .22, .52, .74, 1.0], [hs, hs * .25, 0, 0, to * .30, to])
        return interp(u, [0, .16, .28, .80, .93, 1.0], [17 * ab + 5, 6 * ab, 0, 0, -3 * ab, -9 * ab])
    for s, off, sg in (('l', 0.0, 1), ('r', .5, -1)):
        hip = rz(psi) @ np.array([sg * SK.ANKLE[0], 0, 0]); hw = hip @ perp; al = hip @ d; sep = K['step'] + 3.2 * lat + (1.0 if kind != 'walk' else 0) * lat; ctr = perp * (np.sign(hw) * sep if abs(hw) > 1 else sg * sep) + d * al * (.55 + .45 * lat ** 4) + np.array([0, SK.ANKLE[1] - (1.5 if kind == 'walk' else 2.5) * a, 0]); yawf = psi * .92 + sg * (6 - 3 * (kind != 'walk')); rest = np.array([sg * SK.ANKLE[0], SK.ANKLE[1], 0]); reach = K['reach'] if a > .3 else (1 - K['reach'] - .06 if back else .5); keys = []
        flat = lambda ph: ctr + d * (St * reach - vT * ph)
        p0 = st_pitch(beta); L0 = foot_at(flat(beta), yawf, p0, sg); A0 = ankle_of(L0, yawf, p0, sg); p1 = st_pitch(0.0); L1 = foot_at(flat(0.0), yawf, p1, sg); A1 = ankle_of(L1, yawf, p1, sg); sw = 1 - beta; mv = -d * vT * sw
        for f in range(n + 1):
            ph = (f / n - off) % 1.0
            if f == n and off == 0: ph = 0.0
            if ph <= beta + 1e-9: p = st_pitch(ph); loc = foot_at(flat(ph), yawf, p, sg); bend = max(p, 0) if p > 0 else 0
            else:
                u = (ph - beta) / sw; A = herm(A0, A1, mv * K['k0'], mv * K['k1'], u); pk, pa = K['kick']; pa = pa * (.45 + .55 * max(a, 0)) if not back else pa * .35; ab = max(a, 0) ** .6
                zb = interp(u, [0, .18, pk + .08, .62, .84, 1], [0, .55, 1.0, .72, .22, 0]) if kind != 'walk' else interp(u, [0, .2, .42, .70, .88, 1], [0, .72, 1, .62, .30, 0]); lf = K['lift'] * (.72 + .28 * ab if not back else .62) * (1 - .15 * lat); A[2] = A0[2] * (1 - u) ** 1.5 + A1[2] * u ** 1.5 + (HA * (1 - (1 - u) ** 1.5 - u ** 1.5)) + lf * zb
                p = interp(u, [0, pk, .66, .88, 1], [p0, pa if not back else -6, (12 if kind != 'walk' else 2) * (1 if not back else .5), p1 * .9 - (3 if not back else 0), p1]); loc = loc_from_ankle(A, yawf, p, sg); bend = interp(u, [0, .30, .7, 1], [max(p0, 0), 6, -6 if kind == 'walk' and not back else 0, max(p1, 0)])
                low = min((loc + rfoot(sg, yawf, p) @ q)[2] for q in (heelp(sg), ballp(sg) - [0, 0, SK.BALL[2]], ballp(sg) + [0, 8.5 * math.cos(rad(bend)), 8.5 * math.sin(rad(bend)) - SK.BALL[2]])); 
                if low < .8 * math.sin(math.pi * u): loc[2] += .8 * math.sin(math.pi * u) - low
            o = loc - rest; keys.append((f, dict(x=o[0], y=o[1], z=o[2], yaw=yawf - sg * 0, pitch=p, toe_bend=bend), None))
        c.tracks['foot_' + s] = keys; b0, b1 = off * n, (off + beta) * n
        if b1 <= n: c.plant(s, b0 + (.10 * beta * n if back else .0), b1)
        else: c.plant(s, b0, n); c.plant(s, 0, b1 - n)
        c.ev(int(round(off * n)) % n, f'foot_contact_{s}'); c.ev(int(round((off + beta) * n)) % n, f'foot_off_{s}')
    COG, PEL = [], []
    for f in range(0, n + 1):
        ph = f / n; w = 2 * math.pi; zz = -K['z0'] - (2.6 * lat if kind != 'walk' else 2.4 * lat) - K['bob'] * (1 - .25 * lat) * math.cos(2 * w * (ph - K['zl'])); m = w * (ph - beta / 2); sway = K['sway'] * math.cos(m) * (.5 + .5 * abs(a)); fa = (.8 if kind == 'walk' else 1.4) * math.sin(2 * w * (ph - .06)); pos = perp * sway * (1 if True else 0) + d * fa; pos = pos if perp[0] >= 0 or abs(a) < .2 else np.array([-pos[0], pos[1], 0]) if False else pos
        sx = K['sway'] * math.cos(m); pos = np.array([sx * abs(a) + d[0] * fa, d[1] * fa + (sx * .4 * (1 if d[0] > 0 else -1) if lat > .5 else 0), 0]); lean = K['lean'] * a * (1 if a > 0 else .55); side = K['lean'] * .75 * d[0]
        COG.append([pos[0], pos[1] + lean * .22, zz, lean, side, 0]); PEL.append((3 * (a > 0) + (2 if kind != 'walk' else 0), -K['list'] * math.cos(m) * (1 - .4 * lat), psi - K['yaw'] * a * math.cos(w * ph) * (1 - .3 * lat)))
        tw = K['ctr'] * amp * math.cos(w * (ph - .03)); c.tracks.setdefault('torso', []).append((f, (3 + K['lean'] * .25 * max(a, 0) + (1.0 if kind == 'walk' else 2.2) * math.cos(2 * w * (ph - K['zl'] - .06)), K['list'] * .55 * math.cos(m), tw * a * (1 if abs(a) > .2 else 0) + psi * .22), None)); c.tracks.setdefault('head', []).append((f, (-lean * .55 - 2 - (.8 if kind == 'walk' else 1.4) * math.cos(2 * w * (ph - K['zl'] - .12)), -side * .5, -tw * .35 * a - psi * .10), None))
        aa = K['arm'] * amp * (1 if a > -.3 else .8); q = math.cos(w * (ph - .055)); sgn = 1 if a >= -.2 else -1; e0, e1 = K['el']; ab_l, ab_r = (10, 13) if kind == 'walk' else ((18, 19) if kind == 'run' else (20, 20)); inw = 16 if kind == 'walk' else 24
        sl, sr = -aa * q * sgn, aa * .84 * q * sgn; bias = 0 if kind == 'walk' else (-6 if kind == 'run' else -2); c.tracks.setdefault('arm_l', []).append((f, SW(sl + bias, ab_l, e0 + e1 * sl / max(aa, 1) , inw + (10 if kind != 'walk' else 4) * sl / max(aa, 1), 6), None)); c.tracks.setdefault('arm_r', []).append((f, SW(sr + bias + 1, ab_r, e0 + 8 + e1 * sr / max(aa, 1), inw - 2 + (10 if kind != 'walk' else 4) * sr / max(aa, 1), 4), None))
        c.tracks.setdefault('clav_l', []).append((f, ((1 if kind == 'walk' else 2.5) + (.8 if kind == 'walk' else 1.6) * math.cos(2 * w * (ph - .2)), 5 * sl / 40), None)); c.tracks.setdefault('clav_r', []).append((f, ((1 if kind == 'walk' else 2.5) + (.8 if kind == 'walk' else 1.6) * math.cos(2 * w * (ph - .2)), 5 * sr / 40), None))
    feet = {s: [k[1] for k in c.tracks['foot_' + s]] for s in 'lr'}; pl = {s: [((f / n - o) % 1.0) <= beta + 1e-6 for f in range(n + 1)] for s, o in (('l', 0), ('r', .5))}; Z = fit_height(COG, PEL, feet, pl)
    for f in range(n + 1): COG[f][2] = float(Z[f]); c.tracks.setdefault('cog', []).append((f, tuple(COG[f]), None)); c.tracks.setdefault('pelvis', []).append((f, PEL[f], None))
    c.k(0, head_follow=.55 if kind == 'walk' else .45, fing_l='relax' if kind == 'walk' else (.30, .42, .48, .54, .60, 0, .3), fing_r='relax' if kind == 'walk' else 'soft_fist', neck=(3 + K['lean'] * .10, 0, 0), face={} if kind == 'walk' else dict(brow_down_l=.25, brow_down_r=.25, squint_l=.2, squint_r=.2, jaw=.10 if kind == 'sprint' else .04)); return c

DIRS = [('f', 0, 'forward'), ('fl', 45, 'forward-left'), ('l', 90, 'left strafe'), ('bl', 135, 'back-left'), ('b', 180, 'backward'), ('br', 225, 'back-right'), ('r', 270, 'right strafe'), ('fr', 315, 'forward-right')]
def register():
    for k, g, t in DIRS: gait('walk_' + k, g, 150, {'f': 30, 'b': 30, 'l': 26, 'r': 26}.get(k, 28), 'walk', f'Walk {t}, feet locked to 150 cm/s, facing retained.')
    for k, g, t in DIRS: gait('run_' + k, g, 400, 18 if k in 'lr' else 20, 'run', f'Run {t} with flight phases at 400 cm/s, facing retained.')
    gait('sprint_f', 0, 650, 16, 'sprint', 'Full-effort sprint at 650 cm/s: forward lean, high heel recovery, driving arms.')
