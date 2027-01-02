"""Procedural pose solver, animation helpers and action writer for the MORPHRIG Operative.
Blender coordinates: Z up, character faces -Y, character-left is +X, units meters, 30 FPS.
All motion authored procedurally for this assignment.
"""
import bpy, math
from mathutils import Vector, Matrix, Euler, Quaternion

FPS = 30
RAD = math.radians

DEFORM_BONES = None  # set by init

# ----------------------------------------------------------------------------
# Pose state
# ----------------------------------------------------------------------------
def default_state():
    return {
        'root_x': 0.0, 'root_y': 0.0, 'root_z': 0.0,
        'root_yaw': 0.0, 'root_pitch': 0.0, 'root_roll': 0.0,
        'pelvis_x': 0.0, 'pelvis_y': 0.0, 'pelvis_z': 0.0,
        'pelvis_pitch': 0.0, 'pelvis_roll': 0.0, 'pelvis_yaw': 0.0,
        'spine1_pitch': 0.0, 'spine1_roll': 0.0, 'spine1_yaw': 0.0,
        'spine2_pitch': 0.0, 'spine2_roll': 0.0, 'spine2_yaw': 0.0,
        'spine3_pitch': 0.0, 'spine3_roll': 0.0, 'spine3_yaw': 0.0,
        'neck_pitch': 0.0, 'neck_roll': 0.0, 'neck_yaw': 0.0,
        'head_pitch': 0.0, 'head_roll': 0.0, 'head_yaw': 0.0,
        'eye_yaw': 0.0, 'eye_pitch': 0.0, 'eye_roll': 0.0,
        'eye_L_yaw': None, 'eye_L_pitch': None, 'eye_R_yaw': None, 'eye_R_pitch': None,
        'clav_L_up': 0.0, 'clav_L_fwd': 0.0, 'clav_R_up': 0.0, 'clav_R_fwd': 0.0,
        # arms: FK params
        'arm_L_mode': 0.0, 'arm_R_mode': 0.0,
        'arm_L_fwd': 0.0, 'arm_L_out': 0.0, 'arm_L_twist': 0.0, 'elbow_L_bend': 0.0,
        'arm_R_fwd': 0.0, 'arm_R_out': 0.0, 'arm_R_twist': 0.0, 'elbow_R_bend': 0.0,
        'wrist_L_pitch': 0.0, 'wrist_L_roll': 0.0, 'wrist_L_yaw': 0.0,
        'wrist_R_pitch': 0.0, 'wrist_R_roll': 0.0, 'wrist_R_yaw': 0.0,
        # arm IK targets (character/root-local armature coordinates)
        'hand_L_x': 0.282, 'hand_L_y': 0.0, 'hand_L_z': 0.875,
        'hand_R_x': -0.282, 'hand_R_y': 0.0, 'hand_R_z': 0.875,
        'pole_L_x': 0.35, 'pole_L_y': 0.22, 'pole_L_z': -0.35,
        'pole_R_x': -0.35, 'pole_R_y': 0.22, 'pole_R_z': -0.35,
        # legs: IK defaults (planted neutral)
        'leg_L_mode': 1.0, 'leg_R_mode': 1.0,
        'foot_L_x': 0.106, 'foot_L_y': 0.010, 'foot_L_z': 0.095,
        'foot_R_x': -0.106, 'foot_R_y': 0.010, 'foot_R_z': 0.095,
        'foot_L_pitch': 0.0, 'foot_L_roll': 0.0, 'foot_L_yaw': 0.0,
        'foot_R_pitch': 0.0, 'foot_R_roll': 0.0, 'foot_R_yaw': 0.0,
        'toe_L_pitch': 0.0, 'toe_R_pitch': 0.0,
        'knee_L_x': 0.12, 'knee_L_y': -0.85, 'knee_L_z': 0.0,
        'knee_R_x': -0.12, 'knee_R_y': -0.85, 'knee_R_z': 0.0,
        # FK legs
        'thigh_L_pitch': 0.0, 'thigh_L_roll': 0.0, 'thigh_L_yaw': 0.0,
        'thigh_R_pitch': 0.0, 'thigh_R_roll': 0.0, 'thigh_R_yaw': 0.0,
        'calf_L_bend': 0.0, 'calf_R_bend': 0.0,
        'calf_L_roll': 0.0, 'calf_R_roll': 0.0,
        'foot_L_fk_pitch': 0.0, 'foot_L_fk_roll': 0.0, 'foot_L_fk_yaw': 0.0,
        'foot_R_fk_pitch': 0.0, 'foot_R_fk_roll': 0.0, 'foot_R_fk_yaw': 0.0,
        'toe_L_fk_pitch': 0.0, 'toe_R_fk_pitch': 0.0,
        # fingers
        'grip_L': 0.0, 'grip_R': 0.0, 'spread_L': 0.0, 'spread_R': 0.0,
        'thumb_grip_L': None, 'thumb_grip_R': None,
        # secondary hair
        'hair1_pitch': 0.0, 'hair1_roll': 0.0, 'hair1_yaw': 0.0,
        'hair2_pitch': 0.0, 'hair2_yaw': 0.0,
        'hair3_pitch': 0.0, 'hair3_yaw': 0.0,
        # props
        'blade_extend': 0.0,
        'cell_attach': 0.0,
        'beacon_mode': 'rest',
        'beacon_gx': 0.0, 'beacon_gy': 0.0, 'beacon_gz': 0.0, 'beacon_gyaw': 0.0,
        'face': {},
    }


def make_state(**overrides):
    s = default_state()
    face = overrides.pop('face', None)
    s.update(overrides)
    if face is not None:
        s['face'] = dict(face)
    return s


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_face(a, b, t):
    out = {}
    keys = set(a.keys()) | set(b.keys())
    for k in keys:
        out[k] = lerp(a.get(k, 0.0), b.get(k, 0.0), t)
    return out


def blend_states(a, b, t):
    out = {}
    for k, va in a.items():
        vb = b.get(k, va)
        if k == 'face':
            out[k] = lerp_face(va, vb, t)
        elif isinstance(va, (int, float)) and isinstance(vb, (int, float)):
            out[k] = lerp(float(va), float(vb), t)
        elif isinstance(va, (int, float)) and vb is None:
            out[k] = va if t < 1 else vb
        elif va is None and isinstance(vb, (int, float)):
            out[k] = va if t <= 0 else lerp(0.0, float(vb), t)
        elif va is None and vb is None:
            out[k] = None
        else:
            out[k] = va if t < 0.5 else vb
        # fill keys only in b
    for k, vb in b.items():
        if k not in out:
            va = a.get(k, None)
            if k == 'face':
                out[k] = lerp_face(a.get('face', {}), vb, t)
            elif isinstance(va, (int, float)) and isinstance(vb, (int, float)):
                out[k] = lerp(float(va), float(vb), t)
            elif vb is None:
                out[k] = va
            else:
                out[k] = vb if t >= 0.5 else va
    # clamp modes to nearest of a/b
    for k in ('arm_L_mode', 'arm_R_mode', 'leg_L_mode', 'leg_R_mode'):
        if k in a and k in b:
            out[k] = float(round(lerp(a[k], b[k], t)))
    return out


def smooth(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def ease_inout(t):
    t = max(0.0, min(1.0, t))
    return 0.5 - 0.5 * math.cos(math.pi * t)


def keypose_fn(keyposes, total_frames, ease=True, loop=False):
    """keyposes: list of (frame_index_float, state). Returns fn(frame)->state."""
    kp = sorted(keyposes, key=lambda x: x[0])
    def fn(frame):
        if frame <= kp[0][0]:
            return kp[0][1]
        if frame >= kp[-1][0]:
            return kp[-1][1]
        for i in range(len(kp) - 1):
            f0, s0 = kp[i]; f1, s1 = kp[i + 1]
            if f0 <= frame <= f1:
                u = 0.0 if f1 == f0 else (frame - f0) / (f1 - f0)
                if ease:
                    u = smooth(u)
                return blend_states(s0, s1, u)
        return kp[-1][1]
    return fn


# ----------------------------------------------------------------------------
# Pose solver
# ----------------------------------------------------------------------------
class PoseSolver:
    def __init__(self, rig):
        self.rig = rig
        self.bones = rig.data.bones
        self.names = [b.name for b in self.bones]
        self.parent = {b.name: (b.parent.name if b.parent else None) for b in self.bones}
        self.rest = {b.name: b.matrix_local.copy() for b in self.bones}
        self.rest_inv = {n: m.inverted() for n, m in self.rest.items()}
        self.rest_rot = {n: m.to_3x3().normalized() for n, m in self.rest.items()}
        self.rest_rotq = {n: self.rest_rot[n].to_quaternion() for n in self.names}
        self.length = {n: (self.bones[n].tail_local - self.bones[n].head_local).length for n in self.names}
        # topological order
        order = []
        def visit(n):
            if n in order:
                return
            p = self.parent[n]
            if p:
                visit(p)
            order.append(n)
        for n in self.names:
            visit(n)
        self.order = order
        self.loc = {n: Vector((0, 0, 0)) for n in self.names}
        self.rot = {n: Quaternion((1, 0, 0, 0)) for n in self.names}
        self.M = {n: self.rest[n].copy() for n in self.names}
        self.recompute()

    def reset(self):
        for n in self.names:
            self.loc[n] = Vector((0, 0, 0))
            self.rot[n] = Quaternion((1, 0, 0, 0))

    def recompute(self):
        for n in self.order:
            p = self.parent[n]
            basis = Matrix.Translation(self.loc[n]) @ self.rot[n].to_matrix().to_4x4()
            if p is None:
                self.M[n] = self.rest[n] @ basis
            else:
                self.M[n] = self.M[p] @ self.rest_inv[p] @ self.rest[n] @ basis

    def head(self, name):
        return self.M[name].to_translation()

    def tail(self, name):
        return self.M[name] @ Vector((0, self.length[name], 0))

    def set_axis_rot(self, name, q_world):
        rq = self.rest_rotq[name]
        self.rot[name] = rq.conjugated() @ q_world @ rq

    def set_local_rot(self, name, q):
        self.rot[name] = q

    def set_local_loc(self, name, v):
        self.loc[name] = Vector(v)

    def set_global_rot(self, name, R3):
        R3 = R3.to_3x3().normalized() if hasattr(R3, 'to_3x3') else R3.normalized()
        p = self.parent[name]
        if p is None:
            pre = self.rest_rot[name]
        else:
            pre = self.M[p].to_3x3().normalized() @ self.rest_rot[p].inverted() @ self.rest_rot[name]
        Rb = pre.inverted() @ R3
        self.rot[name] = Rb.to_quaternion()
        self.recompute()

    def set_global_matrix(self, name, M4):
        p = self.parent[name]
        if p is None:
            pre = self.rest[name]
        else:
            pre = self.M[p] @ self.rest_inv[p] @ self.rest[name]
        B = pre.inverted() @ M4
        self.loc[name] = B.to_translation()
        self.rot[name] = B.to_quaternion()
        self.recompute()

    def solve_two_bone(self, upper, lower, target, pole_point):
        """Set global rotations for upper and lower so lower tail reaches target; returns elbow/knee position."""
        S = self.head(upper)
        R = self.tail(lower)  # current wrist/ankle approx; length constraints use rest lengths
        L1 = self.length[upper]
        L2 = self.length[lower]
        W = Vector(target)
        diff = W - S
        d = diff.length
        d_min = abs(L1 - L2) + 1e-4
        d_max = L1 + L2 - 1e-4
        if d < 1e-6:
            diff = Vector((0, 0, -1)); d = d_min; W = S + diff * d
        a = diff / d
        if d > d_max:
            d = d_max; W = S + a * d
        elif d < d_min:
            d = d_min; W = S + a * d
        # pole
        pv = Vector(pole_point) - S
        n = pv - a * pv.dot(a)
        if n.length < 1e-5:
            # fallback perpendicular
            alt = Vector((0, 0, 1)) if abs(a.z) < 0.9 else Vector((0, 1, 0))
            n = alt - a * alt.dot(a)
        n.normalize()
        x = (L1 * L1 - L2 * L2 + d * d) / (2.0 * d)
        h2 = L1 * L1 - x * x
        h = math.sqrt(max(0.0, h2))
        E = S + a * x + n * h
        # desired directions
        d1 = (E - S).normalized()
        d2 = (W - E).normalized()
        rest1 = (self.rest_rot[upper] @ Vector((0, 1, 0))).normalized()
        rest2 = (self.rest_rot[lower] @ Vector((0, 1, 0))).normalized()
        q1 = rest1.rotation_difference(d1)
        R1 = q1.to_matrix() @ self.rest_rot[upper]
        self.set_global_rot(upper, R1)
        q2 = rest2.rotation_difference(d2)
        R2 = q2.to_matrix() @ self.rest_rot[lower]
        self.set_global_rot(lower, R2)
        return E, W


def q_euler_deg(pitch, roll, yaw):
    return Euler((RAD(pitch), RAD(roll), RAD(yaw)), 'XYZ').to_quaternion()


def apply_state(solver, state):
    s = state
    solver.reset()
    # root
    q_root = q_euler_deg(s['root_pitch'], s['root_roll'], s['root_yaw'])
    root_T = Vector((s['root_x'], s['root_y'], s['root_z']))
    solver.set_axis_rot('root', q_root)
    solver.set_local_loc('root', solver.rest_rotq['root'].conjugated() @ root_T)
    # pelvis
    q_pelvis = q_euler_deg(s['pelvis_pitch'], s['pelvis_roll'], s['pelvis_yaw'])
    solver.set_axis_rot('pelvis', q_pelvis)
    p_off = Vector((s['pelvis_x'], s['pelvis_y'], s['pelvis_z']))
    solver.set_local_loc('pelvis', solver.rest_rotq['pelvis'].conjugated() @ p_off)
    # spine
    for bn, pk in (('spine_01', 'spine1'), ('spine_02', 'spine2'), ('spine_03', 'spine3')):
        q = q_euler_deg(s[f'{pk}_pitch'], s[f'{pk}_roll'], s[f'{pk}_yaw'])
        solver.set_axis_rot(bn, q)
    solver.set_axis_rot('neck', q_euler_deg(s['neck_pitch'], s['neck_roll'], s['neck_yaw']))
    solver.set_axis_rot('head', q_euler_deg(s['head_pitch'], s['head_roll'], s['head_yaw']))
    # eyes
    for side in ('L', 'R'):
        yaw = s[f'eye_{side}_yaw']
        pitch = s[f'eye_{side}_pitch']
        if yaw is None: yaw = s['eye_yaw']
        if pitch is None: pitch = s['eye_pitch']
        q = q_euler_deg(pitch, s['eye_roll'], yaw)
        solver.set_axis_rot(f'eye.{side}', q)
    # hair
    solver.set_axis_rot('hair_01', q_euler_deg(s['hair1_pitch'], s['hair1_roll'], s['hair1_yaw']))
    solver.set_axis_rot('hair_02', q_euler_deg(s['hair2_pitch'], 0.0, s['hair2_yaw']))
    solver.set_axis_rot('hair_03', q_euler_deg(s['hair3_pitch'], 0.0, s['hair3_yaw']))
    # clavicles
    for side, sgn in (('L', 1.0), ('R', -1.0)):
        up = s[f'clav_{side}_up']; fwd = s[f'clav_{side}_fwd']
        q = Quaternion((0, 0, 1), RAD(-sgn * fwd)) @ Quaternion((0, 1, 0), RAD(-sgn * up))
        solver.set_axis_rot(f'clavicle.{side}', q)
    solver.recompute()

    # arms
    for side, sgn in (('L', 1.0), ('R', -1.0)):
        mode = int(round(s[f'arm_{side}_mode']))
        if mode == 0:
            fwd = s[f'arm_{side}_fwd']; out = s[f'arm_{side}_out']; twist = s[f'arm_{side}_twist']
            q_u = q_euler_deg(-fwd, -sgn * out, sgn * twist)
            solver.set_axis_rot(f'upperarm.{side}', q_u)
            bend = s[f'elbow_{side}_bend']
            solver.set_axis_rot(f'lowerarm.{side}', Quaternion((1, 0, 0), RAD(-bend)))
            qw = q_euler_deg(s[f'wrist_{side}_pitch'], s[f'wrist_{side}_roll'], s[f'wrist_{side}_yaw'])
            solver.set_axis_rot(f'hand.{side}', qw)
            solver.recompute()
        else:
            solver.recompute()
            target = root_T + q_root @ Vector((s[f'hand_{side}_x'], s[f'hand_{side}_y'], s[f'hand_{side}_z']))
            S = solver.head(f'upperarm.{side}')
            pole = S + q_root @ Vector((s[f'pole_{side}_x'], s[f'pole_{side}_y'], s[f'pole_{side}_z']))
            solver.solve_two_bone(f'upperarm.{side}', f'lowerarm.{side}', target, pole)
            # hand orientation follows forearm with rest-frame wrist offsets
            qw = q_euler_deg(s[f'wrist_{side}_pitch'], s[f'wrist_{side}_roll'], s[f'wrist_{side}_yaw'])
            R_delta_lower = solver.M[f'lowerarm.{side}'].to_3x3().normalized() @ solver.rest_rot[f'lowerarm.{side}'].inverted()
            R_des = R_delta_lower @ qw.to_matrix() @ solver.rest_rot[f'hand.{side}']
            solver.set_global_rot(f'hand.{side}', R_des)

    # legs
    for side, sgn in (('L', 1.0), ('R', -1.0)):
        mode = int(round(s[f'leg_{side}_mode']))
        if mode == 1:
            solver.recompute()
            target = root_T + q_root @ Vector((s[f'foot_{side}_x'], s[f'foot_{side}_y'], s[f'foot_{side}_z']))
            H = solver.head(f'thigh.{side}')
            pole = H + q_root @ Vector((s[f'knee_{side}_x'], s[f'knee_{side}_y'], s[f'knee_{side}_z']))
            solver.solve_two_bone(f'thigh.{side}', f'calf.{side}', target, pole)
            qf = q_euler_deg(s[f'foot_{side}_pitch'], s[f'foot_{side}_roll'], s[f'foot_{side}_yaw'])
            R_foot = (q_root @ qf).to_matrix() @ solver.rest_rot[f'foot.{side}']
            solver.set_global_rot(f'foot.{side}', R_foot)
            solver.set_axis_rot(f'toe.{side}', Quaternion((1, 0, 0), RAD(s[f'toe_{side}_pitch'])))
            solver.recompute()
        else:
            q_t = q_euler_deg(s[f'thigh_{side}_pitch'], s[f'thigh_{side}_roll'], s[f'thigh_{side}_yaw'])
            solver.set_axis_rot(f'thigh.{side}', q_t)
            q_c = Quaternion((1, 0, 0), RAD(s[f'calf_{side}_bend']))
            if s.get(f'calf_{side}_roll', 0.0):
                q_c = Quaternion((0, 1, 0), RAD(s[f'calf_{side}_roll'])) @ q_c
            solver.set_axis_rot(f'calf.{side}', q_c)
            q_f = q_euler_deg(s[f'foot_{side}_fk_pitch'], s[f'foot_{side}_fk_roll'], s[f'foot_{side}_fk_yaw'])
            solver.set_axis_rot(f'foot.{side}', q_f)
            solver.set_axis_rot(f'toe.{side}', Quaternion((1, 0, 0), RAD(s[f'toe_{side}_fk_pitch'])))
            solver.recompute()

    # fingers
    finger_factors = {'index': 1.0, 'middle': 1.0, 'ring': 1.0, 'pinky': 0.95, 'thumb': 0.75}
    spread_sign = {'index': -1.0, 'middle': -0.3, 'ring': 0.45, 'pinky': 1.0, 'thumb': 0.0}
    for side, sgn, gripkey in (('L', 1.0, 'grip_L'), ('R', -1.0, 'grip_R')):
        grip = s[gripkey]
        spread = s[f'spread_{side}']
        for fname in ('thumb', 'index', 'middle', 'ring', 'pinky'):
            if fname == 'thumb':
                tg = s.get(f'thumb_grip_{side}', None)
                g = grip * 0.8 if tg is None else tg
            else:
                g = s.get(f'curl_{fname}_{side}', None)
                if g is None:
                    g = grip
                g = g * 1.0
            if fname == 'thumb':
                curls = [25.0 * g, 35.0 * g, 30.0 * g]
                sp = 0.0
            else:
                curls = [52.0 * g * finger_factors[fname], 62.0 * g * finger_factors[fname], 42.0 * g * finger_factors[fname]]
                sp = spread_sign[fname] * spread * 12.0
            for seg in range(3):
                bn = f'{fname}_{seg+1:02d}.{side}'
                q = Quaternion((0, 1, 0), RAD(sgn * curls[seg]))
                if seg == 0 and abs(sp) > 1e-5:
                    q = Quaternion((1, 0, 0), RAD(sp)) @ q
                solver.set_axis_rot(bn, q)
    solver.recompute()

    # props
    if abs(s['blade_extend']) > 1e-6:
        solver.loc['blade.L'] = Vector((0.0, s['blade_extend'], 0.0))
        solver.recompute()

    # power cell attached to right hand
    if s['cell_attach'] > 0.5:
        M_hand = solver.M['hand.R']
        delta_hand = M_hand @ solver.rest_inv['hand.R']
        # cell rest mesh transform known from build
        cell_rest_center = Vector((0.309, 0.011, 0.991))
        cell_axis = Vector((0.008, -0.006, -0.058)).normalized()
        palm_center = Vector((-0.292, -0.012, 0.815))
        q_align = cell_axis.rotation_difference(Vector((0.0, 1.0, 0.0)))
        D_grip_rest = Matrix.Translation(palm_center) @ q_align.to_matrix().to_4x4() @ Matrix.Translation(-cell_rest_center)
        D_pose = delta_hand @ D_grip_rest
        M_bone = D_pose @ solver.rest['prop_cell']
        solver.set_global_matrix('prop_cell', M_bone)

    # beacon prop modes
    bmode = s['beacon_mode']
    beacon_rest_origin = Vector((0.185, 0.095, 0.972))
    if bmode == 'ground':
        gpos = Vector((s['beacon_gx'], s['beacon_gy'], s['beacon_gz']))
        gyaw = q_euler_deg(0, 0, s['beacon_gyaw']).to_matrix().to_4x4()
        D = Matrix.Translation(gpos) @ gyaw @ Matrix.Translation(-beacon_rest_origin)
        M_bone = D @ solver.rest['prop_beacon']
        solver.set_global_matrix('prop_beacon', M_bone)
    elif bmode == 'hand_R':
        M_hand = solver.M['hand.R']
        delta_hand = M_hand @ solver.rest_inv['hand.R']
        palm_center = Vector((-0.292, -0.015, 0.800))
        D_grip_rest = Matrix.Translation(palm_center - beacon_rest_origin)
        D_pose = delta_hand @ D_grip_rest
        M_bone = D_pose @ solver.rest['prop_beacon']
        solver.set_global_matrix('prop_beacon', M_bone)
    solver.recompute()


# ----------------------------------------------------------------------------
# Blender action writer
# ----------------------------------------------------------------------------
def ensure_action(rig, name):
    if name in bpy.data.actions:
        bpy.data.actions.remove(bpy.data.actions[name])
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    rig.animation_data_create()
    rig.animation_data.action = action
    return action


def write_action_frames(rig, solver, name, frame_states, interpolate_prev=True):
    """frame_states: list of (frame_number_int, state) sampled at every frame.
    Computes all deform bone loc/quat, writes FCurves in bulk. Returns action."""
    action = ensure_action(rig, name)
    deform = [b.name for b in rig.data.bones if b.use_deform]
    nframes = len(frame_states)
    # gather arrays per bone/channel
    locs = {b: [] for b in deform}
    quats = {b: [] for b in deform}
    prev_q = {}
    for fi, (frame, st) in enumerate(frame_states):
        apply_state(solver, st)
        for b in deform:
            locs[b].append(solver.loc[b].copy())
            q = solver.rot[b].copy()
            if b in prev_q and q.dot(prev_q[b]) < 0.0:
                q.negate()
            prev_q[b] = q
            quats[b].append(q)
    frames = [f for f, _ in frame_states]
    # write fcurves
    for b in deform:
        for idx in range(3):
            path = f'pose.bones["{b}"].location'
            fc = action.fcurve_ensure_for_datablock(rig, path, index=idx)
            fc.keyframe_points.add(nframes)
            co = []
            for i in range(nframes):
                co.extend((float(frames[i]), float(locs[b][i][idx])))
            fc.keyframe_points.foreach_set('co', co)
            fc.keyframe_points.foreach_set('interpolation', [1] * nframes)  # LINEAR=1
            fc.update()
        for idx in range(4):
            path = f'pose.bones["{b}"].rotation_quaternion'
            fc = action.fcurve_ensure_for_datablock(rig, path, index=idx)
            fc.keyframe_points.add(nframes)
            co = []
            for i in range(nframes):
                co.extend((float(frames[i]), float(quats[b][i][idx])))
            fc.keyframe_points.foreach_set('co', co)
            fc.keyframe_points.foreach_set('interpolation', [1] * nframes)
            fc.update()
    return action


def write_shape_action(obj, name, frame_values):
    """frame_values: list of (frame, dict shape->value). Writes action on shape keys datablock."""
    sk = obj.data.shape_keys
    if sk is None:
        return None
    if name in bpy.data.actions:
        bpy.data.actions.remove(bpy.data.actions[name])
    action = bpy.data.actions.new(name)
    action.use_fake_user = True
    sk.animation_data_create()
    sk.animation_data.action = action
    keys = [kb.name for kb in sk.key_blocks if kb.name != 'Basis']
    # collect union of used keys
    used = set()
    for _, vals in frame_values:
        used.update(vals.keys())
    frames = [f for f, _ in frame_values]
    for k in sorted(used):
        if k not in sk.key_blocks:
            continue
        fc = action.fcurve_ensure_for_datablock(sk, f'key_blocks["{k}"].value', index=0)
        fc.keyframe_points.add(len(frames))
        co = []
        for i in range(len(frames)):
            co.extend((float(frames[i]), float(frame_values[i][1].get(k, 0.0))))
        fc.keyframe_points.foreach_set('co', co)
        fc.keyframe_points.foreach_set('interpolation', [1] * len(frames))
        fc.update()
    return action


# ----------------------------------------------------------------------------
# Common pose helpers
# ----------------------------------------------------------------------------
def root_delta_pose(s):
    return Vector((s['root_x'], s['root_y'], s['root_z'])), q_euler_deg(s['root_pitch'], s['root_roll'], s['root_yaw'])


def foot_z_for_pitch(pitch_deg):
    """Approximate ankle height above ground (rest ankle z=0.095) to keep the foot on the floor for a pitch."""
    p = RAD(pitch_deg)
    if pitch_deg > 0:
        return 0.095 + 0.135 * math.sin(p)
    return 0.095 + 0.080 * math.sin(-p)


def add_hair_sway(face_dict, amount):
    pass


def facial_preset(name):
    """Named expression presets as shape key weight dicts."""
    presets = {
        'neutral': {},
        'joy_confidence': {'mouth_smile_L': 0.95, 'mouth_smile_R': 0.95, 'cheek_raise_L': 0.75, 'cheek_raise_R': 0.75,
                           'squint_L': 0.30, 'squint_R': 0.30, 'brow_raise_L': 0.35, 'brow_raise_R': 0.35,
                           'mouth_wide': 0.15},
        'anger': {'brow_lower_L': 1.0, 'brow_lower_R': 1.0, 'squint_L': 0.55, 'squint_R': 0.55,
                  'mouth_frown_L': 0.75, 'mouth_frown_R': 0.75, 'mouth_close': 0.35, 'jaw_open': 0.18,
                  'cheek_raise_L': 0.25, 'cheek_raise_R': 0.25},
        'concern_sadness': {'brow_raise_L': 0.55, 'brow_raise_R': 0.55, 'brow_lower_L': 0.0, 'brow_lower_R': 0.0,
                            'mouth_frown_L': 0.8, 'mouth_frown_R': 0.8, 'mouth_close': 0.25,
                            'cheek_raise_L': 0.1, 'cheek_raise_R': 0.1, 'squint_L': 0.15, 'squint_R': 0.15},
        'surprise': {'brow_raise_L': 1.0, 'brow_raise_R': 1.0, 'jaw_open': 0.55, 'mouth_funnel': 0.2,
                     'cheek_raise_L': 0.1, 'cheek_raise_R': 0.1, 'mouth_wide': 0.05},
        'pain': {'squint_L': 0.95, 'squint_R': 0.95, 'brow_lower_L': 0.8, 'brow_lower_R': 0.8,
                 'mouth_wide': 0.35, 'jaw_open': 0.35, 'mouth_frown_L': 0.5, 'mouth_frown_R': 0.5,
                 'cheek_raise_L': 0.4, 'cheek_raise_R': 0.4},
        'focus': {'squint_L': 0.35, 'squint_R': 0.35, 'brow_lower_L': 0.55, 'brow_lower_R': 0.55,
                  'mouth_close': 0.4, 'mouth_frown_L': 0.15, 'mouth_frown_R': 0.15},
    }
    return dict(presets.get(name, {}))

VISEME_PARAMS = {
    'viseme_SIL': dict(),
    'viseme_AA': dict(jaw=1.0, wide=0.32),
    'viseme_AE': dict(jaw=0.72, wide=0.50, smile=0.15),
    'viseme_EE': dict(jaw=0.42, wide=0.82, smile=0.22),
    'viseme_IH': dict(jaw=0.34, wide=0.52, smile=0.10),
    'viseme_OH': dict(jaw=0.72, pucker=0.32, funnel=0.35, wide=0.05),
    'viseme_OO': dict(jaw=0.42, pucker=0.78, funnel=0.60),
    'viseme_UH': dict(jaw=0.38, pucker=0.48, funnel=0.28, wide=0.05),
    'viseme_PP': dict(close=1.0, pucker=0.18),
    'viseme_MM': dict(close=0.85, pucker=0.12),
    'viseme_FF': dict(jaw=0.10, lower_raise=1.0, close=0.35, wide=0.15),
    'viseme_TH': dict(jaw=0.18, wide=0.15, tongue_out=0.85, tongue_raise=0.25),
    'viseme_SS': dict(jaw=0.10, wide=0.68, smile=0.10),
    'viseme_CH': dict(jaw=0.20, wide=0.20, pucker=0.35, funnel=0.18),
    'viseme_RR': dict(jaw=0.30, pucker=0.52, wide=0.08),
    'viseme_LL': dict(jaw=0.42, wide=0.22, tongue_raise=0.85, tongue_out=0.15),
    'viseme_NN': dict(jaw=0.18, wide=0.24, close=0.10, tongue_raise=0.35),
}
