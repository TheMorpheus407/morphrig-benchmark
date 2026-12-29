"""MORPHRIG - animation authoring layer (Blender).

A Clip is a set of sparse tracks in semantic units (cm, degrees, character space).  `Builder` writes them as F-curves on
Operative_Rig controls (editable action <name>), evaluates the rig and bakes the export skeleton (BAKED_<name>).
"""
import bpy, math, json
import numpy as np
from mathutils import Vector, Matrix, Quaternion, Euler
import mr_skeleton as SK, mr_face as FC, mr_rig
from mr_pose import Pose, FINGERS, FN, BL, DB

FPS = 30
S = 'c_settings'
CLIPS = {}
R3 = {'cog_r': 'c_cog', 'pelvis': 'c_pelvis', 'torso': 'c_torso', 'chest': 'c_spine_04', 'neck': 'c_neck', 'head': 'c_head', 'eyes': 'c_eyes'}
FOOT_KEYS = ('roll', 'toe_tip', 'heel_twist', 'ball_twist', 'bank', 'ankle_pitch')

def foot_quat(side, pitch, lean, yaw):
    """foot control rotation: pitch about the foot's own lateral axis (natural toe-out), then lean, then yaw"""
    a = math.radians(SK.FOOT_YAW) * (1 if side == 'l' else -1); Z = lambda t: Quaternion((0, 0, 1), t); return Z(math.radians(yaw)) @ Quaternion((0, 1, 0), math.radians(lean)) @ Z(a) @ Quaternion((1, 0, 0), math.radians(pitch)) @ Z(-a)

def W(pos, point, palm, elbow=None, sp='root'): return ('w', tuple(pos), tuple(point), tuple(palm), elbow, sp)
def SW(swing, abd=8, elbow=15, inward=10, palm=0, wrist=0, dev=0):
    """relaxed / swinging arm in chest space: swing fwd+, abduction, elbow flexion, forearm inward turn, palm yaw, wrist flexion"""
    return ('s', swing, abd, elbow, inward, palm, wrist, dev)

def swing_target(side, v):
    _, sw, ab, el, inw, palm, wr, dev = v; sg = 1 if side == 'l' else -1; a, b, e, i = map(math.radians, (sw, ab, el, inw))
    d1 = np.array([math.sin(b), math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b)]); f = np.array([-math.sin(i), math.cos(i), 0.0]); f = f - d1 * (f @ d1); f /= np.linalg.norm(f); d2 = d1 * math.cos(e) + f * math.sin(e)
    ax = np.cross(d1, f); inner = np.array([-1.0, 0, 0]); n = inner - d2 * (inner @ d2); n /= np.linalg.norm(n); q = np.cross(d2, n); p = math.radians(palm); pm = n * math.cos(p) + q * math.sin(p)
    w = math.radians(wr); hd = d2 * math.cos(w) + pm * math.sin(w); pm2 = pm * math.cos(w) - d2 * math.sin(w); dv = math.radians(dev); fw = np.cross(pm2, hd); hd = hd * math.cos(dv) + fw * math.sin(dv)
    m = np.array([sg, 1, 1]); wrist = SK.SHOULDER + d1 * SK.UARM_LEN + d2 * SK.FARM_LEN; elb = SK.SHOULDER + d1 * SK.UARM_LEN; mid = .5 * (SK.SHOULDER + wrist); eh = elb - mid
    if np.linalg.norm(eh) < 1.5: eh = -f + .2 * d1 * 0
    return ('w', tuple(wrist * m), tuple(hd * m), tuple(pm2 * m), tuple(eh * m), 'chest')

class Clip:
    def __init__(s, name, n, form='one_shot', base=None, end='base', layer='full_body', root='in_place', speed=0.0, entry='ready', exit_='ready', interrupt='', desc='', group=''):
        s.name, s.n, s.form, s.layer, s.root, s.speed, s.entry, s.exit, s.interrupt, s.desc, s.group = name, n, form, layer, root, speed, entry, exit_, interrupt, desc, group
        s.tracks = {}; s.events = []; s.contacts = {'l': [], 'r': []}; s.lag = {}; s.base = dict(base or {}); s.loop = form == 'loop'; s.pose = form == 'pose'; s.hand_lock = []; s.dense = False; s.notes = {}
        s.end = s.base if (isinstance(end, str) and end == 'base') else end; CLIPS[name] = s
    def k(s, f, ease=None, **tr):
        for t, v in tr.items(): s.tracks.setdefault(t, []).append((f, v, ease))
        return s
    def ev(s, f, name, **data): s.events.append(dict(frame=f, name=name, **data)); return s
    def plant(s, side, a, b): s.contacts[side].append((a, b)); return s
    def finish(s):
        """complete all tracks with base / end values"""
        for t in set(s.base) | set(s.tracks):
            q = sorted(s.tracks.get(t, []), key=lambda e: e[0]); fr = [e[0] for e in q]
            if 0 not in fr and t in s.base: q.insert(0, (0, s.base[t], None))
            if s.loop and s.n not in fr and q: q.append((s.n, q[0][1], None))
            elif s.end is not None and s.n not in fr and t in (s.end or {}) and not s.pose: q.append((s.n, s.end[t], None))
            s.tracks[t] = q
        return s

# ============================================================================ builder
class Builder:
    def __init__(s, scene):
        s.sc = scene; s.rig = scene['rig']; s.skel = scene['skel']; s.P = Pose(s.rig); s.map = json.loads(s.rig['export_map']); s.act = None; s.names = list(SK.BONES); s.rest = {n: s.skel.data.bones[n].matrix_local.copy() for n in s.names}; s.par = {n: SK.BONES[n]['parent'] for n in s.names}
        s.rl = {n: ((s.rest[s.par[n]].inverted() @ s.rest[n]) if s.par[n] else s.rest[n]) for n in s.names}; s.bpy = bpy.context.scene; s.bpy.render.fps = FPS; s.obs = [o for o, _ in scene['meshes']]
        for pb in s.rig.pose.bones: pb.rotation_mode = pb.rotation_mode
    # ---- F-curve helpers
    def new_action(s, name, idblock, idtype):
        a = bpy.data.actions.get(name)
        if a: bpy.data.actions.remove(a)
        a = bpy.data.actions.new(name); a.use_fake_user = True; sl = a.slots.new(idtype, 'Operative'); cb = a.layers.new('Base').strips.new(type='KEYFRAME').channelbag(sl, ensure=True); idblock.animation_data_create(); idblock.animation_data.action = a; idblock.animation_data.action_slot = sl; return a, cb
    def curve(s, cb, path, idx, fr, val, ease=None, interp='BEZIER', loop=False, group=''):
        fc = cb.fcurves.find(path, index=idx) or cb.fcurves.new(path, index=idx, group_name=group); n = len(fr)
        for k in range(len(fc.keyframe_points) - 1, -1, -1): fc.keyframe_points.remove(fc.keyframe_points[k])
        fc.keyframe_points.add(n); fc.keyframe_points.foreach_set('co', np.stack([fr, val], 1).astype(np.float32).ravel())
        for i, kp in enumerate(fc.keyframe_points):
            e = ease[i] if ease else None; kp.interpolation = {'lin': 'LINEAR', 'const': 'CONSTANT'}.get(e, interp); kp.handle_left_type = kp.handle_right_type = {'vec': 'VECTOR', 'auto': 'AUTO'}.get(e, 'AUTO_CLAMPED')
        if loop and n > 1:
            m = fc.modifiers.new('CYCLES') if not fc.modifiers else fc.modifiers[0]
        fc.update(); return fc
    def vec(s, cb, path, rows, fr, ease, loop, group, interp='BEZIER'):
        A = np.array(rows, float)
        for i in range(A.shape[1]): s.curve(cb, path, i, fr, A[:, i], ease, interp, loop, group)
    def offset(s, path, idx, add):
        """add a per-frame offset to an existing curve of the current action; frames without offset keep their keys"""
        fc = s.act.layers[0].strips[0].channelbag(s.act.slots[0]).fcurves.find(path, index=idx); on = np.where(np.abs(add) > 1e-6)[0]; a, z = max(int(on[0]) - 1, 0), min(int(on[-1]) + 1, len(add) - 1); v = {f: fc.evaluate(f) + float(add[f]) for f in range(a, z + 1)}
        for k in range(len(fc.keyframe_points) - 1, -1, -1):
            if a <= fc.keyframe_points[k].co.x <= z: fc.keyframe_points.remove(fc.keyframe_points[k])
        for f, x in v.items(): kp = fc.keyframe_points.insert(f, x, options={'FAST'}); kp.interpolation = 'BEZIER'; kp.handle_left_type = kp.handle_right_type = 'AUTO_CLAMPED'
        fc.update()
    # ---- write one clip
    def write(s, c):
        c.finish(); mr_rig.reset_pose(s.rig); rig = s.rig; act, cb = s.new_action(c.name, rig, 'OBJECT'); s.act = act; act.use_frame_range = True; act.frame_start, act.frame_end = 0, max(c.n, 1); act.use_cyclic = c.loop; pp = lambda b: f'pose.bones["{b}"]'; L = c.loop
        lag = lambda t: c.lag.get(t, 0)
        def fr(t, q): return [min(max(e[0] + (lag(t) if 0 < e[0] < c.n else 0), 0), c.n) for e in q]
        ez = lambda q: [e[2] for e in q]
        for t, q in c.tracks.items():
            if not q: continue
            F, E = fr(t, q), ez(q)
            if t == 'cog':
                s.vec(cb, pp('c_cog') + '.location', [BL(e[1][:3]) for e in q], F, E, L, 'c_cog'); s.quat(cb, 'c_cog', [Euler([math.radians(x) for x in e[1][3:6]], 'XYZ').to_quaternion() for e in q], F, E, L)
            elif t == 'root': s.vec(cb, pp('c_root') + '.location', [BL(e[1][:3]) for e in q], F, E, L, 'c_root'); s.quat(cb, 'c_root', [Euler((0, 0, math.radians(e[1][3]))).to_quaternion() for e in q], F, E, L)
            elif t in R3:
                v = [(e[1][1], 0, e[1][0]) if t == 'eyes' else e[1] for e in q]; s.quat(cb, R3[t], [Euler([math.radians(x) for x in e], 'XYZ').to_quaternion() for e in v], F, E, L)          # eyes = (yaw left, pitch down)
            elif t in ('clav_l', 'clav_r'): sg = 1 if t[-1] == 'l' else -1; s.quat(cb, 'c_clavicle_' + t[-1], [Euler((0, math.radians(-sg * e[1][0]), math.radians(-sg * e[1][1]))).to_quaternion() for e in q], F, E, L)
            elif t in ('fing_l', 'fing_r'):
                rows = np.array([FINGERS[e[1]] if isinstance(e[1], str) else e[1] for e in q], float); b = 'c_fingers' + t[-2:]
                for i, k in enumerate([f'curl_{f}' for f in FN] + ['spread', 'thumb_opp']): s.curve(cb, f'{pp(b)}["{k}"]', 0, F, rows[:, i], E, loop=L, group=b)
            elif t in ('foot_l', 'foot_r'): s.foot(cb, t[-1], q, F, E, L)
            elif t in ('head_follow', 'blade', 'look_head', 'eye_track'): s.curve(cb, f'{pp(S)}["{t}"]', 0, F, [e[1] for e in q], E, loop=L, group=S)
            elif t == 'look': s.vec(cb, pp('c_look') + '.location', [BL(np.array(e[1]) - (SK.HEAD_ORIGIN + [0, 160, 0])) for e in q], F, E, L, 'c_look')
            elif t == 'emitter': s.vec(cb, pp('c_emitter_r') + '.location', [(0, -e[1] * .01, 0) for e in q], F, E, L, 'c_emitter_r')
            elif t in ('cell_space', 'beacon_space'): s.curve(cb, f'{pp(S)}["{t}"]', 0, F, [e[1] for e in q], ['const'] * len(q), group=S)
            elif t in ('face', 'arm_l', 'arm_r', 'cell', 'beacon'): pass
            else: raise KeyError(t)
        s.face(c, cb); s.P.upd(); s.knees(c, cb); s.arms(c, cb); s.props(c, cb); return act
    def quat(s, cb, bone, Q, F, E, L):
        out = []; 
        for q in Q:
            q = q.normalized()
            if out and out[-1].dot(q) < 0: q.negate()
            out.append(q)
        s.vec(cb, f'pose.bones["{bone}"].rotation_quaternion', [tuple(q) for q in out], F, E, L, bone)
    def foot(s, cb, side, q, F, E, L):
        """value: dict(x,y,z,yaw,pitch,lean,toe_bend, roll.. , knee=(x,y,z))"""
        b = 'c_foot_ik_' + side; D = [e[1] for e in q]; g = lambda d, k: d.get(k, 0.0); s.vec(cb, f'pose.bones["{b}"].location', [BL((g(d, 'x'), g(d, 'y'), g(d, 'z'))) for d in D], F, E, L, b)
        s.quat(cb, b, [foot_quat(side, g(d, 'pitch'), g(d, 'lean'), g(d, 'yaw')) for d in D], F, E, L); s.quat(cb, 'c_toe_' + side, [Quaternion((1, 0, 0), math.radians(-g(d, 'toe_bend'))) for d in D], F, E, L)
        for k in FOOT_KEYS:
            if any(k in d for d in D): s.curve(cb, f'pose.bones["{b}"]["{k}"]', 0, F, [g(d, k) for d in D], E, loop=L, group=b)
    def knees(s, c, cb):
        """knee poles: always ahead of the knee, perpendicular to the hip-ankle axis, turned with the foot. d['knee'] = extra (left, fwd, up) bias in cm at the knee"""
        pb = s.rig.pose.bones; bn = s.rig.data.bones; fr_all = sorted({min(max(e[0] + (c.lag.get(t, 0) if 0 < e[0] < c.n else 0), 0), c.n) for t in ('foot_l', 'foot_r', 'cog', 'pelvis') for e in c.tracks.get(t, [])})
        if not fr_all: return
        if len(fr_all) > 1 and not c.pose:                         # denser sampling keeps the pole valid between sparse body keys
            g = [fr_all[0]]
            for f in fr_all[1:]: m = int(math.ceil((f - g[-1]) / 4)); g += [g[-1] + (f - g[-1]) * k / m for k in range(1, m)] + [f] if m > 1 else [f]
            fr_all = sorted(set(round(x, 3) for x in g))
        loc = {'l': [], 'r': []}; tr = {q: [(e[0], e[1].get('knee', (0, 0, 0))) for e in c.tracks.get('foot_' + q, [])] or [(0, (0, 0, 0))] for q in 'lr'}
        for f in fr_all:
            s.bpy.frame_set(int(math.floor(f)), subframe=f - math.floor(f))
            for q in 'lr':
                sg = 1 if q == 'l' else -1; h = pb['o_thigh_' + q].head.copy(); an = pb['m_ankle_' + q].head.copy(); PR = pb['o_pelvis'].matrix.to_3x3() @ bn['o_pelvis'].matrix_local.to_3x3().inverted(); FR = pb['c_foot_ik_' + q].matrix.to_3x3(); ff = PR.inverted() @ (FR @ Vector((0, -1, 0))); yr = math.atan2(ff.x, -ff.y) if abs(ff.z) < .85 else 0; yr = max(min(yr, 1.2), -1.2) * .72 + sg * .06; d = PR @ Vector((math.sin(yr), -math.cos(yr), 0)); u = (an - h).normalized(); d = d - u * d.dot(u)
                if d.length < .2: d = d + (PR @ Vector((0, 0, 1))) * .5; d = d - u * d.dot(u)
                kx = [np.interp(f, [t for t, _ in tr[q]], [k[i] for _, k in tr[q]]) for i in range(3)]; P = h + (an - h) * .5 + d.normalized() * .9 + BL(kx) * 3.0; par = pb['m_knee_space_' + q].matrix @ bn['m_knee_space_' + q].matrix_local.inverted() @ bn['c_knee_pole_' + q].matrix_local; loc[q].append(tuple(par.inverted() @ P))
        for q in 'lr': s.vec(cb, f'pose.bones["c_knee_pole_{q}"].location', loc[q], fr_all, [None] * len(fr_all), c.loop, 'c_knee_pole_' + q)
    def face(s, c, cb):
        q = c.tracks.get('face', []); 
        if not q: return
        rows = []
        for f, v, e in q:
            d = {}
            for part in (v if isinstance(v, (list, tuple)) else [v]):
                if isinstance(part, str): part = (part, 1.0)
                if isinstance(part, tuple): src = FC.EXPRESSIONS.get(part[0]) or FC.VISEMES.get(part[0]) or {}; part = {k: x * part[1] for k, x in src.items()}
                for k, x in part.items(): d[k] = d.get(k, 0) + x
            rows.append((f, d, e))
        for k in sorted({k for _, d, _ in rows for k in d}): s.curve(cb, f'pose.bones["c_face"]["{k}"]', 0, [r[0] for r in rows], [min(max(r[1].get(k, 0), 0), 1.2) for r in rows], [r[2] for r in rows], loop=c.loop, group='face')
    def arms(s, c, cb):
        P = s.P
        for side in 'rl':                                   # right first: the left hand may hold on to the right emitter / forearm
            q = c.tracks.get('arm_' + side); 
            if not q: continue
            t = 'arm_' + side; F = [min(max(e[0] + (c.lag.get(t, 0) if 0 < e[0] < c.n else 0), 0), c.n) for e in q]; out = {b: [] for b in ('upperarm', 'lowerarm', 'hand')}; locks = [l for l in c.hand_lock if l[0] == side]
            for f, (f0, v, e) in zip(F, q):
                s.bpy.frame_set(int(math.floor(f)), subframe=f - math.floor(f)); M, el = s.resolve(side, v, f); el = s.swivel(side, M, el); P.ik_hand(side, M, el); r = P.snap_fk(side); r['hand'] = s.limit_wrist(side, r['hand'])
                for b in out: out[b].append(r[b].copy())
                P.setp('arm_ik_' + side, 0.0)
            for b in out: s.quat(cb, f'c_{b}_fk_{side}', out[b], F, [e[2] for e in q], c.loop)
            if locks: s.lock(c, cb, side, locks)
    def resolve(s, side, v, f):
        """arm spec -> (armature space hand matrix, elbow hint). callables get (builder, frame) and return a spec or (matrix, elbow)"""
        P = s.P
        if callable(v): v = v(s, f)
        if isinstance(v[0], Matrix): return v
        if v[0] == 's': v = swing_target(side, v)
        _, pos, pt, pm, el, sp = v; M = P.rel(P.hand_matrix(side, pos, pt, pm), sp)
        if el is not None and sp not in ('root', None): b = P.space_bone('l', sp); q = (P.pb[b].matrix.to_3x3() @ P.bones[b].matrix_local.to_3x3().inverted()) @ Vector((el[0], -el[1], el[2])); el = (q.x, -q.y, q.z)          # hint turns with its space
        return M, el
    def swivel(s, side, M, hint, prev=None):
        """rotate the elbow hint about the shoulder-wrist axis until upper arm and forearm clear the torso and the thighs"""
        import mr_body_sculpt as BS
        pb = s.P.pb; bn = s.P.bones; S0 = np.array(pb['o_upperarm_' + side].head) * 100; W0 = np.array(M.translation) * 100; hint = hint if hint is not None else ((.5 if side == 'l' else -.5), -.6, -.6); h = np.array(DB(hint)); d = W0 - S0; D = np.linalg.norm(d); L1, L2 = SK.UARM_LEN, SK.FARM_LEN; D2 = min(max(D, 6.0), L1 + L2 - .05); n = d / max(D, 1e-6); a = (L1 * L1 - L2 * L2 + D2 * D2) / (2 * D2); rr = math.sqrt(max(L1 * L1 - a * a, .01)); u = h - n * (h @ n)
        if np.linalg.norm(u) < 1e-3: return hint
        u /= np.linalg.norm(u); v = np.cross(n, u); ph = np.radians(np.linspace(-140, 140, 57)); dirs = np.cos(ph)[:, None] * u + np.sin(ph)[:, None] * v; E = S0 + n * a + dirs * rr; W1 = S0 + n * D2
        pts = np.stack([E * .75 + S0 * .25, E, E * .7 + W1 * .3, E * .4 + W1 * .6], 1); rad_ = np.array([4.0, 3.6, 3.9, 3.5]) + (0 if side == 'l' else .6); cost = (np.degrees(ph) / 75) ** 2; P1 = pts.reshape(-1, 3) * .01; H1 = np.hstack([P1, np.ones((len(P1), 1))])
        for bone, lo, hi, ex in (('o_spine_04', 124, 150, 1.4), ('o_spine_02', 106, 126, .9), ('o_pelvis', 84, 108, 1.0)):
            T = np.array(bn[bone].matrix_local) @ np.linalg.inv(np.array(pb[bone].matrix)); q = (H1 @ T.T)[:, :3] * [100, -100, 100]; sd = (BS.torso_sdf(q) if bone != 'o_pelvis' else BS.trouser_sdf(q, False)).reshape(len(ph), 4) - ex - rad_; ok = ((q[:, 2] > lo) & (q[:, 2] <= hi)).reshape(len(ph), 4); cost = cost + (np.where(ok, np.clip(.8 - sd, 0, 12), 0) ** 2).sum(1) * .8
        for t in 'lr':
            A, B_ = np.array(pb['o_thigh_' + t].head) * 100, np.array(pb['o_calf_' + t].head) * 100; ab = B_ - A; q = pts.reshape(-1, 3); k = np.clip((q - A) @ ab / (ab @ ab), .1, 1); sd = (np.linalg.norm(q - A - k[:, None] * ab, axis=1) - (9.2 - 3.2 * k)).reshape(len(ph), 4) - rad_; cost = cost + (np.clip(.5 - sd, 0, 12) ** 2).sum(1) * .5
        ro, be = s.wrist(side, M, dirs, n, S0 + n * a + dirs * rr, W1); cost = cost + (np.clip(np.abs(ro) - 72, 0, None) / 12) ** 2 + (np.clip(be - 70, 0, None) / 12) ** 2          # the elbow gives way before the wrist twists past its range
        if prev is not None: pv = np.array(DB(prev)); pv = pv - n * (pv @ n); pv /= max(np.linalg.norm(pv), 1e-6); cost = cost + (1 - dirs @ pv) * 14
        b = dirs[int(cost.argmin())]; return (b[0], -b[1], b[2])
    def wrist(s, side, M, dirs, n, E, W1):
        """forearm roll and wrist bend (degrees) that every candidate elbow position would need for the hand matrix M"""
        bn = s.P.bones; Rl = np.array(bn['o_lowerarm_' + side].matrix_local)[:3, :3]; Rh = np.array(bn['o_hand_' + side].matrix_local)[:3, :3]; g = lambda b: np.array(bn[b + side].head_local); u0 = g('o_lowerarm_') - g('o_upperarm_'); f0 = g('o_hand_') - g('o_lowerarm_'); h0 = np.cross(u0, f0); h0 = Rl.T @ (h0 / np.linalg.norm(h0)); f0 = Rl.T @ (f0 / np.linalg.norm(f0)); h0 = h0 - f0 * (h0 @ f0); h0 /= np.linalg.norm(h0); A = np.stack([f0, h0, np.cross(f0, h0)], 1)
        f = W1 - E; f = f / np.linalg.norm(f, axis=1, keepdims=True); h = np.cross(dirs, n); h = h - f * (h * f).sum(1, keepdims=True); h /= np.linalg.norm(h, axis=1, keepdims=True); B = np.stack([f, h, np.cross(f, h)], 2); Ri = B @ A.T; R = np.swapaxes(Ri, 1, 2) @ np.array(M)[:3, :3] @ (Rl.T @ Rh).T
        return np.degrees(2 * np.arctan2(R[:, 0, 2] - R[:, 2, 0], 1 + R[:, 0, 0] + R[:, 1, 1] + R[:, 2, 2])), np.degrees(np.arccos(np.clip(R[:, 1, 1], -1, 1)))
    def limit_wrist(s, side, q, roll=88, bend=80):
        """clamp a hand key to the range of a real forearm; contacts are held by the IK lock and stay exact"""
        bn = s.P.bones; rr = (bn['o_lowerarm_' + side].matrix_local.to_3x3().inverted() @ bn['o_hand_' + side].matrix_local.to_3x3()).to_quaternion(); R = rr @ q @ rr.inverted(); R = -R if R.w < 0 else R; t = 2 * math.atan2(R.y, R.w); t = (t + math.pi) % (2 * math.pi) - math.pi; T = Quaternion((0, 1, 0), t); S_ = R @ T.inverted(); S_ = -S_ if S_.w < 0 else S_; a = 2 * math.acos(min(S_.w, 1.0)); lim = lambda x, m: math.copysign(m * (1 + .25 * math.tanh((abs(x) - m) / m * 1.5)), x) if abs(x) > m else x
        t2, a2 = lim(t, math.radians(roll)), lim(a, math.radians(bend)); ax = Vector((S_.x, S_.y, S_.z)); S2 = Quaternion(ax.normalized(), a2) if ax.length > 1e-6 else Quaternion(); return (rr.inverted() @ (S2 @ Quaternion((0, 1, 0), t2)) @ rr).normalized()
    def posed(s, bone, p):
        """rest-space sculpt point carried by the current pose of a rig bone -> armature space"""
        return s.P.pb[bone].matrix @ s.P.bones[bone].matrix_local.inverted() @ BL(p)
    def carry(s, bone): return s.P.pb[bone].matrix @ s.P.bones[bone].matrix_local.inverted()
    def lock(s, c, cb, side, locks):
        """true IK hand during contact intervals: (side, f0, f1, fn(frame)->W spec) keyed every frame; blends in/out over 2 frames"""
        P = s.P; fr, infl, mats, poles = [], [], [], []; ip = f'pose.bones["{S}"]["arm_ik_{side}"]'
        for _, f0, f1, fn in locks:
            b0, b1 = max(f0 - 2, 0), min(f1 + 2, c.n); prev = None
            for f in range(b0, b1 + 1):
                s.bpy.frame_set(f); P.setp('arm_ik_' + side, 0.0); P.upd(); M, el = s.resolve(side, fn, min(max(f, f0), f1)); el = s.swivel(side, M, el, prev); prev = el; w = 1.0 if f0 <= f <= f1 else (0.0 if f in (b0, b1) and b0 != f0 and b1 != f1 or (f < f0 and f == b0 and b0 != f0) or (f > f1 and f == b1 and b1 != f1) else .5)
                sh = P.pb['o_upperarm_' + side].head; mid = .5 * (sh + M.translation); pm_ = mid + DB(el or (0, -1, -.3)) * .6; rb = P.bones['c_elbow_pole_' + side].matrix_local; par = P.pb['c_spine_04']; loc = (par.matrix @ P.bones['c_spine_04'].matrix_local.inverted() @ rb).inverted() @ pm_
                hs = P.pb['c_root'].matrix @ P.bones['c_root'].matrix_local.inverted() @ P.bones['c_hand_ik_' + side].matrix_local; fr.append(f); infl.append(w); mats.append(hs.inverted() @ M); poles.append(loc)
        b = 'c_hand_ik_' + side; s.vec(cb, f'pose.bones["{b}"].location', [m.translation for m in mats], fr, ['lin'] * len(fr), False, b); s.quat(cb, b, [m.to_quaternion() for m in mats], fr, ['lin'] * len(fr), False); s.vec(cb, f'pose.bones["c_elbow_pole_{side}"].location', poles, fr, ['lin'] * len(fr), False, 'c_elbow_pole_' + side)
        F, V = [0], [0.0]
        for f, w in zip(fr, infl): F.append(f); V.append(w)
        F.append(c.n); V.append(V[-1] if fr[-1] >= c.n else 0.0); u = {}
        for f, w in zip(F, V): u[f] = max(w, u.get(f, 0)) if f in fr else w
        k = sorted(u); s.curve(cb, ip, 0, k, [u[f] for f in k], ['lin'] * len(k), group=S)
    def props(s, c, cb):
        """cell / beacon: list of (frame, space, spec). spec None = keep world pose across the space switch, else local (x,y,z) offset or matrix"""
        P = s.P; idx = dict(cell=('cell_space', {'emitter': 0, 'hand_l': 1, 'root': 2}), beacon=('beacon_space', {'dock': 0, 'hand_l': 1, 'root': 2}))
        for pr, (key, sp) in idx.items():
            q = c.tracks.get(pr); 
            if not q: continue
            b = 'c_' + pr; F, SPV, LOC, ROT = [], [], [], []; base = {'emitter': 'c_emitter_r', 'dock': 'o_pelvis', 'hand_l': 'o_hand_l', 'root': 'c_root'}
            for f, v, e in q:
                space, spec = v; s.bpy.frame_set(int(f)); par = P.pb[base[space]].matrix @ P.bones[base[space]].matrix_local.inverted() @ P.bones[b].matrix_local; M = spec(s, f) if callable(spec) else (P.pb[b].matrix.copy() if spec == 'keep' else par @ (spec or Matrix())); m = par.inverted() @ M; F.append(f); SPV.append(sp[space]); LOC.append(m.translation.copy()); ROT.append(m.to_quaternion())
                s.curve(cb, f'pose.bones["{S}"]["{key}"]', 0, F, SPV, ['const'] * len(F), group=S); s.vec(cb, f'pose.bones["{b}"].location', LOC, F, [x[2] or 'const' for x in q[:len(F)]], False, b); s.quat(cb, b, ROT, F, [x[2] or 'const' for x in q[:len(F)]], False)
    # ---- bake
    def bake(s, c, sim=True):
        """evaluate every frame -> dict(mats {bone: (n+1,4,4)}, face {shape: (n+1)})"""
        N = max(c.n, 1); pb = s.rig.pose.bones; M = np.zeros((N + 1, len(s.names), 4, 4)); fb = pb['c_face']; keys = FC.SHAPES; face = np.zeros((N + 1, len(keys))); ik = np.zeros(N + 1)
        for f in range(N + 1):
            s.bpy.frame_set(f)
            for i, n in enumerate(s.names): M[f, i] = np.array(pb[s.map[n]].matrix)
            face[f] = s.face_values(pb)
            for q in 'lr': ik[f] = max(ik[f], (pb['o_foot_' + q].head - pb['m_ankle_' + q].head).length * 100)
        r = dict(M=M, face=face, clip=c, ik=ik)
        if sim: secondary(s, r, c)
        return r
    def face_values(s, pb):
        fb = pb['c_face']; e = pb['c_eyes'].matrix_basis.to_euler('XYZ').x; out = []; d = {k: float(fb[k]) for k in FC.SHAPES}; deg = math.degrees(e)
        for q in 'lr': d['lid_down_' + q] = min(d['lid_down_' + q] + max(deg, 0) / 32, 1.2); d['lid_up_' + q] = min(d['lid_up_' + q] + max(-deg, 0) / 26, 1.2); k = min(max(d['blink_' + q] + .46 * d['lid_down_' + q], 0), 1); d['blink_mid_' + q] = 4 * k * (1 - k)
        return [d[k] for k in FC.SHAPES]
    def basis(s, r):
        """world matrices -> parent-relative pose channels (loc, quat) per bone"""
        M = r['M']; ix = {n: i for i, n in enumerate(s.names)}; out = {}
        for n in s.names:
            i = ix[n]; p = s.par[n]; loc = M[:, i] if p is None else np.linalg.inv(M[:, ix[p]]) @ M[:, i]; b = np.linalg.inv(np.array(s.rl[n])) @ loc; Q = [Matrix(m[:3, :3]).to_quaternion() for m in b]
            for k in range(1, len(Q)):
                if Q[k].dot(Q[k - 1]) < 0: Q[k].negate()
            out[n] = (b[:, :3, 3], np.array([tuple(q) for q in Q]))
        return out
    def write_baked(s, c, r, scale=1.0, skel=None, name=None, eps=2e-5):
        skel = skel or s.skel; act, cb = s.new_action(name or 'BAKED_' + c.name, skel, 'OBJECT'); act.use_frame_range = True; act.frame_start, act.frame_end = 0, max(c.n, 1); act.use_cyclic = c.loop; B = s.basis(r); fr = np.arange(len(r['M']), dtype=float)
        for n, (l, q) in B.items():
            for i in range(3):
                if n in ('root',) or np.abs(l[:, i]).max() > eps: s.fast(cb, f'pose.bones["{n}"].location', i, fr, l[:, i] * scale, n)
            for i in range(4): s.fast(cb, f'pose.bones["{n}"].rotation_quaternion', i, fr, q[:, i], n)
        return act
    def fast(s, cb, path, i, fr, v, g):
        if np.ptp(v) < 1e-7: fr, v = fr[[0, -1]], v[[0, -1]]
        fc = cb.fcurves.new(path, index=i, group_name=g); fc.keyframe_points.add(len(fr)); fc.keyframe_points.foreach_set('co', np.stack([fr, v], 1).astype(np.float32).ravel()); fc.keyframe_points.foreach_set('interpolation', np.ones(len(fr), dtype=np.int32)); fc.update()

# ============================================================================ secondary motion
CHAINS = {'hair': dict(par='head', k=5200, damp=135, sag=.30, limit=20), 'strap': dict(par='pelvis', k=1300, damp=62, sag=.85, limit=52)}
def secondary(s, r, c):
    """damped springs on the hair lock and the hip strap. The modelled shape is the rest shape of an upright body; `sag` lets it fall towards the ground when the parent tilts. Loops are iterated until periodic."""
    ix = {n: i for i, n in enumerate(s.names)}; M = r['M']; N = len(M) - 1; sub = 6; dt = 1 / FPS / sub
    for ch, p in CHAINS.items():
        bones = [f'{ch}_0{i}' for i in (1, 2, 3)]; tipL = [np.linalg.norm(np.array(SK.BONES[b]['tail']) - SK.BONES[b]['head']) * .01 for b in bones]; tail0 = [np.array([0, L, 0, 1.0]) for L in tipL]; P0 = M[:, ix[p['par']]]; R0 = [np.array(s.rl[b]) for b in bones]; RD = np.array(s.rest[p['par']])[:3, :3].T @ np.array([0, 0, -1.0]); ang = None; laps = 3 if c.loop else 1; pre = 0 if c.loop else 45; vel = [np.zeros(3) for _ in bones]; base = [np.zeros(3) for _ in bones]; pos = None
        for lap in range(laps):
            for f_ in range(-pre, N + 1):                                # one-shots first settle in their entry pose
                f = max(f_, 0); f1 = min(max(f_ + 1, 0), N)
                for k in range(sub if f < N else 1):
                    a = k / sub; Pm = P0[f] * (1 - a) + P0[f1] * a; cur = Pm; newp = []
                    for i, b in enumerate(bones):
                        anim = cur @ R0[i]; h = anim[:3, 3]; tgt = (anim @ tail0[i])[:3]
                        if pos is None or len(newp) >= len(pos): x = tgt.copy()
                        else: x = pos[i].copy()
                        d = tgt - h; L = np.linalg.norm(d); down = np.array([0, 0, -1.0]) - Pm[:3, :3] @ RD; d = d / L + p['sag'] * down; d = d / np.linalg.norm(d) * L; tgt = h + d; acc = p['k'] * (tgt - x); vel[i] = (vel[i] + acc * dt) / (1 + p['damp'] * dt); xn = x + vel[i] * dt; e = xn - h; e = e / max(np.linalg.norm(e), 1e-6); d0 = d / L; ca = np.clip(e @ d0, -1, 1); lim = math.radians(p['limit'])
                        if math.acos(ca) > lim: t = e - d0 * ca; t = t / max(np.linalg.norm(t), 1e-6); e = d0 * math.cos(lim) + t * math.sin(lim)
                        e = collide(s, M, f, ix, h, e, L, ch, tgt); xn = h + e * L
                        if pos is not None:                                        # no link swings faster than 24 rad/s about its own joint
                            vb = (h - base[i]) / dt; vr = (xn - x) / dt - vb; sp = np.linalg.norm(vr); mx = L * 24.0
                            if sp > mx: vr = vr * mx / sp; e = x + (vb + vr) * dt - h; e = e / max(np.linalg.norm(e), 1e-6); e = on_floor(h, e, L); xn = h + e * L
                            vel[i] = vb + vr
                        else: vel[i] = np.zeros(3)
                        base[i] = h; newp.append(xn); q = Vector((anim @ tail0[i])[:3] - h).rotation_difference(Vector(e)).to_matrix(); m = np.eye(4); m[:3, :3] = np.array(q) @ anim[:3, :3]; m[:3, 3] = h; cur = m
                        if k == 0 and lap == laps - 1 and f_ >= 0: M[f, ix[b]] = m
                    pos = newp
        if c.loop:                                                   # close the residual gap smoothly
            for b in bones:
                i = ix[b]; A, B_ = M[0, i].copy(), M[N, i].copy(); 
                for f in range(N + 1): w = f / N; M[f, i, :3, 3] += (A - B_)[:3, 3] * w; q = Matrix(B_[:3, :3]).to_quaternion().rotation_difference(Matrix(A[:3, :3]).to_quaternion()); M[f, i, :3, :3] = np.array((Quaternion().slerp(q, w)).to_matrix()) @ M[f, i, :3, :3]

def collide(s, M, f, ix, h, e, L, ch, tgt):
    """keep out of the skull / thigh, but never push further out than the modelled rest position"""
    if ch == 'hair': c = M[f, ix['head'], :3, 3] + M[f, ix['head'], :3, :3] @ np.array([0, .055, -.015]); r = .088
    else:
        i = ix['thigh_r']; a = M[f, i, :3, 3]; b = M[f, ix['calf_r'], :3, 3]; t = np.clip(((h + e * L - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1); c = a + (b - a) * t; r = .112
    r = min(r, np.linalg.norm(tgt - c) - .004); x = h + e * L; d = x - c; n = np.linalg.norm(d)
    if n < r: x = c + d / max(n, 1e-6) * r; e = x - h; e /= max(np.linalg.norm(e), 1e-6); x = h + e * L
    return on_floor(h, e, L)

def on_floor(h, e, L):
    """tilt a link up until its tip rests on the floor"""
    if h[2] + e[2] * L < .014: v = np.array([e[0], e[1], 0.0]); v = v / max(np.linalg.norm(v), 1e-6); s_ = np.clip((.014 - h[2]) / L, -1, 1); e = v * math.sqrt(1 - s_ * s_) + np.array([0, 0, s_])
    return e

# ============================================================================ checks
def check(s, r):
    """numeric quality report of a baked clip"""
    c = r['clip']; M = r['M']; ix = {n: i for i, n in enumerate(s.names)}; rep = {}; N = len(M) - 1; rest = {n: np.array(s.rest[n]) for n in s.names}
    def pt(bone, p): q = np.linalg.inv(rest[bone]) @ np.append(np.array(SK.bl(p)), 1); return (M[:, ix[bone]] @ q)[:, :3] * 100
    def spd(f):
        t = np.linspace(f, f + 1, 21); q = np.array(c.notes['speed_curve'], float); return float(np.mean(np.interp(t, q[:, 0], q[:, 1]))) / FPS
    v = np.array([-c.notes.get('vel', (0, 0))[0], c.notes.get('vel', (0, 0))[1]]) / FPS if 'vel' in c.notes else np.zeros(2); worst = 0; lowest = 9
    for side in 'lr':
        m = np.array([1 if side == 'l' else -1, 1, 1]); fy = math.radians(SK.FOOT_YAW); fw = np.array([m[0] * math.sin(fy), math.cos(fy), 0]); an = SK.ANKLE * m; bp = SK.BALL * m; heel = pt('foot_' + side, np.array([an[0], an[1], 0]) - fw * 7.4); ball = pt('ball_' + side, (bp[0], bp[1], 0)); toe = pt('ball_' + side, (bp[0] + m[0] * .8, bp[1] + 8.5, 1.2)); lowest = min(lowest, heel[:, 2].min(), ball[:, 2].min(), toe[:, 2].min())
        for a, b in c.contacts[side]:
            a, b = int(math.ceil(a)), int(math.floor(b))
            for f in range(a, b):
                f0, f1 = f % N if c.loop else f, (f + 1) % N if c.loop else f + 1
                if f1 == 0: f1 = N
                k = min((heel, ball), key=lambda q: max(q[f0, 2], q[f1, 2])); d = (k[f1, :2] - k[f0, :2]) * [1, 1]; d = d - (v if 'vel' in c.notes else np.array([0, spd(f)]) if 'speed_curve' in c.notes else 0); worst = max(worst, float(np.hypot(*d)))
    rep['slide_cm_per_frame'] = round(worst, 3); rep['ik_err'] = round(float(r['ik'].max()), 2); rep['foot_min_z'] = round(float(lowest), 2)
    if c.loop: rep['loop_gap_cm'] = round(float(np.abs(M[0, :, :3, 3] - M[N, :, :3, 3]).max() * 100), 4)
    P = M[:, :, :3, 3] * 100; a = np.diff(P, 2, axis=0) if N > 1 else np.zeros((1, len(s.names), 3)); j = np.linalg.norm(a, axis=2); b = np.unravel_index(j.argmax(), j.shape); rep['max_acc'] = (s.names[b[1]], int(b[0]) + 1, round(float(j.max()), 1)); hd = {}
    for n in ('hand_l', 'hand_r', 'head', 'lowerarm_l', 'lowerarm_r', 'calf_l', 'calf_r'): hd[n] = float(P[:, ix[n], 2].min())
    rep['low'] = {k: round(x, 1) for k, x in hd.items() if x < 9}; cl = clearance(s, r); bad = {k: v for k, v in cl.items() if v[0] < -1.0}
    if bad: rep['pen'] = bad
    return rep

def clearance(s, r):
    """signed distance (cm) of arm samples to torso / pelvis / thighs / head surfaces, evaluated in the rest space of the nearest body bone"""
    import mr_body_sculpt as BS
    M = r['M']; ix = {n: i for i, n in enumerate(s.names)}; F = len(M); out = {}; RI = {n: np.linalg.inv(np.array(s.rest[n])) for n in s.names}; RW = {n: np.array(s.rest[n]) for n in s.names}
    def to_rest(P, bone):
        inv = np.linalg.inv(M[:, ix[bone]]); q = np.einsum('fij,fkj->fki', RW[bone] @ inv, np.concatenate([P, np.ones(P.shape[:2] + (1,))], 2))[..., :3] * 100; q[..., 1] *= -1; return q
    for side in 'lr':
        A = [M[:, ix[b + '_' + side], :3, 3] for b in ('lowerarm', 'hand')]; tip = (M[:, ix['hand_' + side]] @ np.array([0, .085, 0, 1.0]))[:, :3]; e, w = A; pts = np.stack([e, e * .66 + w * .34, e * .33 + w * .67, w, .5 * (w + tip), tip], 1); rad_ = np.array([3.4, 3.8, 3.3, 2.4, 1.6, 1.2]) + (0 if side == 'l' else .5); best = np.full(pts.shape[:2], 99.0); who = np.full(pts.shape[:2], '', dtype=object)
        for bone, lo, hi, extra in (('spine_04', 126, 152, 1.4), ('spine_02', 108, 126, .9), ('pelvis', 84, 108, 1.0)):
            q = to_rest(pts, bone); d = BS.torso_sdf(q.reshape(-1, 3)).reshape(best.shape) if bone != 'pelvis' else BS.trouser_sdf(q.reshape(-1, 3), False).reshape(best.shape); d = d - extra - rad_; ok = (q[..., 2] > lo) & (q[..., 2] <= hi) & (np.abs(q[..., 0]) < 24); d = np.where(ok, d, 99); m = d < best; best = np.where(m, d, best); who = np.where(m, bone, who)
        for t in 'lr':
            a, b = M[:, ix['thigh_' + t], :3, 3], M[:, ix['calf_' + t], :3, 3]; ab = b - a; u = np.clip(np.einsum('fkj,fj->fk', pts - a[:, None], ab) / np.einsum('fj,fj->f', ab, ab)[:, None], .12, 1); c_ = a[:, None] + ab[:, None] * u[..., None]; d = np.linalg.norm(pts - c_, axis=2) * 100 - (9.2 - 3.2 * u) - rad_; m = d < best; best = np.where(m, d, best); who = np.where(m, 'thigh_' + t, who)
        q = to_rest(pts, 'head'); d = np.linalg.norm((q - (SK.HEAD_ORIGIN + [0, -6, .5])) / [7.2, 9.6, 11.4], axis=2); d = (d - 1) * 8 - rad_ * .8; m = d < best; best = np.where(m, d, best); who = np.where(m, 'head', who)
        k = np.unravel_index(best.argmin(), best.shape); out[side] = (round(float(best[k]), 1), who[k], 'f%d' % k[0], ('elbow', 'fore1', 'fore2', 'wrist', 'palm', 'fingers')[k[1]])
    return out


# ============================================================================ skinned ground / penetration test
class Skinner:
    """linear blend skinning of a cached LOD in numpy: true mesh heights without Blender's modifier stack"""
    def __init__(s, builder, parts, lod=2):
        import mr_weights as WT
        s.b = builder; V, Wt, tag = [], [], []
        for p in parts:
            L = p['lods'][lod]; u = np.unique(np.concatenate([np.array(q) for q in L['F']])); V.append(np.asarray(L['V'])[u]); Wt.append(np.asarray(L['W'])[u]); tag += [p['name']] * len(u)
        s.V = np.hstack([np.array([SK.bl(v) for v in np.vstack(V)]), np.ones((sum(map(len, V)), 1))]); w = np.vstack(Wt); s.k = np.argsort(-w, 1)[:, :6]; s.w = np.take_along_axis(w, s.k, 1); s.w /= s.w.sum(1, keepdims=True); s.tag = np.array(tag); s.RI = np.array([np.linalg.inv(np.array(builder.rest[n])) for n in builder.names]); s.dom = np.array(builder.names)[w.argmax(1)]
    def pose(s, M): X = M @ s.RI; return np.einsum('ij,ijkl,il->ik', s.w, X[s.k], s.V, optimize=True)[:, :3] * 100
    def lowest(s, M): P = s.pose(M); i = P[:, 2].argmin(); return float(P[i, 2]), s.tag[i], s.dom[i]

def fit_ground(b, sk, c, frames, target=0.0, it=5, include=('pelvis', 'spine', 'neck', 'head', 'hip', 'clavicle')):
    """adjust the cog height keys so that the trunk rests exactly on the floor at the given frames"""
    keep = np.array([any(d.startswith(e) for e in include) for d in sk.dom]) & ~np.isin(sk.tag, ('beacon', 'beacon_dock', 'hair', 'strap', 'pouches'))
    for _ in range(it):
        b.write(c); worst = 0
        for f in frames:
            b.bpy.frame_set(int(f)); M = np.array([np.array(b.rig.pose.bones[b.map[n]].matrix) for n in b.names]); z = sk.pose(M)[keep, 2].min() - target; worst = max(worst, abs(z))
            q = c.tracks['cog']; c.tracks['cog'] = [(g, (v[0], v[1], v[2] - z, *v[3:]), e) if abs(g - f) < .01 else (g, v, e) for g, v, e in q]
        if worst < .08: break
    b.write(c); return worst

def floor_correct(b, sk, c, slack=.4, exclude=('foot', 'ball', 'hand', 'index', 'middle', 'ring', 'pinky', 'thumb', 'hair', 'strap'), passes=4):
    """floor clips: raise the body wherever trunk / limbs would sink below the floor; smoothed and keyed on c_cog every 2nd frame.
    Repeated, because raising the body also moves the knees and elbows that are held by IK."""
    keep = np.array([not any(d.startswith(e) for e in exclude) for d in sk.dom]); b.write(c); N = c.n; pb = b.rig.pose.bones; first = 0.0
    for it in range(passes):
        need = np.zeros(N + 1); cog = np.zeros((N + 1, 6))
        for f in range(N + 1):
            b.bpy.frame_set(f); M = np.array([np.array(pb[b.map[n]].matrix) for n in b.names]); z = sk.pose(M)[keep, 2].min(); need[f] = max(0, -z - slack); l = pb['c_cog'].location; e = pb['c_cog'].rotation_quaternion.to_euler('XYZ'); cog[f] = (l.x * 100, -l.y * 100, l.z * 100, *[math.degrees(x) for x in e])
        if it == 0: first = float(need.max())
        if need.max() < .25: break
        s = need.copy()
        for _ in range(3): q = np.pad(s, 1, mode='edge'); s = np.maximum(need, .25 * q[:-2] + .5 * q[1:-1] + .25 * q[2:])
        if c.end is not None and need[N] < .05: s[N] = 0
        if need[0] < .05: s[0] = 0
        for i in range(1, N + 1):
            for k in (3, 4, 5):
                d = cog[i, k] - cog[i - 1, k]; cog[i, k] -= 360 * round(d / 360)
        keys = sorted({0, N, *range(0, N + 1, 2)}); c.tracks['cog'] = [(f, (cog[f, 0], cog[f, 1], cog[f, 2] + s[f], cog[f, 3], cog[f, 4], cog[f, 5]), None) for f in keys]; b.write(c)
    return first

def toe_lift(b, sk, c, slack=.5, passes=3):
    """raise a foot control in the frames where a toe or heel would swing through the floor; dense keys only there"""
    N = c.n; side = {q: np.array([d in (f'foot_{q}', f'ball_{q}') for d in sk.dom]) for q in 'lr'}; pb = b.rig.pose.bones; top = 0.0
    for _ in range(passes):
        need = {q: np.zeros(N + 1) for q in 'lr'}
        for f in range(N + 1):
            b.bpy.frame_set(f); P = sk.pose(np.array([np.array(pb[b.map[n]].matrix) for n in b.names]))
            for q in 'lr': need[q][f] = max(0, -P[side[q], 2].min() - slack)
        if max(v.max() for v in need.values()) < .15: break
        for q, v in need.items():
            if v.max() < .15: continue
            s = v.copy()
            for _ in range(3): k = np.pad(s, 1, mode='edge'); s = np.maximum(v, .25 * k[:-2] + .5 * k[1:-1] + .25 * k[2:])
            if v[0] < .05: s[0] = 0
            if v[N] < .05: s[N] = 0
            b.offset(f'pose.bones["c_foot_ik_{q}"].location', 2, s * .01); top = max(top, float(s.max()))
    return top

def finger_lift(b, sk, c, slack=.4, passes=3):
    """open (palm down) or close (palm up) single fingers in the frames where their tips would sink into the floor"""
    N = c.n; fn = ('thumb', 'index', 'middle', 'ring', 'pinky'); pb = b.rig.pose.bones; G_ = {(f, q): np.array([d.startswith(f) and d.endswith('_' + q) for d in sk.dom]) for f in fn for q in 'lr'}; ix = {n: i for i, n in enumerate(b.names)}; top = 0.0
    for _ in range(passes):
        need = {k: np.zeros(N + 1) for k in G_}
        for f in range(N + 1):
            b.bpy.frame_set(f); M = np.array([np.array(pb[b.map[n]].matrix) for n in b.names]); P = sk.pose(M)
            for (fi, q), m in G_.items():
                d = -P[m, 2].min() - slack
                if d > 0: h, i, p = (M[ix[n + '_' + q], :3, 3] for n in ('hand', 'index_01', 'pinky_01')); up = np.cross(i - h, p - h)[2] * (1 if q == 'l' else -1); need[(fi, q)][f] = d * (-1 if up > 0 else 1)
        if max(np.abs(v).max() for v in need.values()) < .15: break
        for (fi, q), v in need.items():
            if np.abs(v).max() < .15: continue
            a = np.abs(v); s = a.copy()
            for _ in range(2): k = np.pad(s, 1, mode='edge'); s = np.maximum(a, .25 * k[:-2] + .5 * k[1:-1] + .25 * k[2:])
            if a[0] < .05: s[0] = 0
            if a[N] < .05: s[N] = 0
            b.offset(f'pose.bones["c_fingers_{q}"]["curl_{fi}"]', 0, s * (np.sign(v.sum()) or 1) / 12.0); top = max(top, float(s.max()))
    return top

LAST = {}
def produce(b, sk, c, sim=True):
    """write + (floor correction) + bake + secondary motion: the one entry point used by every tool"""
    if c.notes.get('floor') and sk is not None: c.notes['floor_lift'] = round(floor_correct(b, sk, c), 2)
    else: b.write(c)
    if sk is not None and not c.pose and not c.loop: c.notes['toe_lift'] = round(toe_lift(b, sk, c), 2); c.notes['finger_lift'] = round(finger_lift(b, sk, c), 2)
    r = b.bake(c, sim); LAST[c.name] = r['M'][-1]
    if c.notes.get('held_from') in LAST:                                 # a held pose keeps hair and strap exactly as the clip before left them
        for i, n in enumerate(b.names):
            if n.startswith(('hair', 'strap')): r['M'][:, i] = LAST[c.notes['held_from']][i]
    return r
