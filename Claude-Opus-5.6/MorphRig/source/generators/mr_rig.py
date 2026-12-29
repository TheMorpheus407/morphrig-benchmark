"""MORPHRIG - animator control rig + export skeleton (runs inside Blender).

Operative_Skeleton : 93 deform/export bones, one root, connected hierarchy. Every bone copies one rig bone.
Operative_Rig      : c_* controls, m_* mechanism, o_* result bones.
World-aligned controls use Blender axes: +rx = pitch forward, +ry = lean to the character's left, +rz = turn left.
"""
import bpy, json, math
import numpy as np
from mathutils import Vector, Matrix, Quaternion
import mr_skeleton as SK

B = SK.BONES; bl = lambda p: Vector(SK.bl(p)); dirb = lambda v: Vector((v[0], -v[1], v[2]))
FINGERS = ('thumb', 'index', 'middle', 'ring', 'pinky')
SETTINGS = 'c_settings'

def new_armature(name, coll):
    a = bpy.data.armatures.new(name); o = bpy.data.objects.new(name, a); coll.objects.link(o); return o

def make_skeleton(coll):
    o = new_armature('Operative_Skeleton', coll); bpy.context.view_layer.objects.active = o; bpy.ops.object.mode_set(mode='EDIT'); eb = o.data.edit_bones
    for n, b in B.items():
        e = eb.new(n); e.head = bl(b['head']); e.tail = bl(b['tail']); e.align_roll(dirb(b['z'])); e.parent = eb[b['parent']] if b['parent'] else None; e.use_connect = False; e.use_deform = True
    bpy.ops.object.mode_set(mode='OBJECT'); o.data.display_type = 'STICK'; o.show_in_front = True; return o

class RigBuilder:
    def __init__(s, coll):
        s.ob = new_armature('Operative_Rig', coll); s.spec = []; s.map = {}; s.cols = {}
    def org(s, name, src, parent, coll='mechanism'): b = B[src]; s.spec.append((name, parent, bl(b['head']), bl(b['tail']), dirb(b['z']), coll)); return name
    def wld(s, name, parent, pos, size=.08, coll='body'): p = bl(pos) if not isinstance(pos, Vector) else pos; s.spec.append((name, parent, p, p + Vector((0, size, 0)), Vector((0, 0, 1)), coll)); return name
    def raw(s, name, parent, head, tail, z, coll='mechanism'): s.spec.append((name, parent, head, tail, z, coll)); return name
    def make(s):
        o = s.ob; bpy.context.view_layer.objects.active = o; bpy.ops.object.mode_set(mode='EDIT'); eb = o.data.edit_bones
        for c in ('body', 'arms', 'hands', 'legs', 'face', 'props', 'secondary', 'mechanism'): s.cols[c] = o.data.collections.new(c)
        for n, p, h, t, z, c in s.spec: e = eb.new(n); e.head = h; e.tail = t; e.align_roll(z); e.use_deform = False; s.cols[c].assign(e)
        for n, p, *_ in s.spec:
            if p: eb[n].parent = eb[p]
        bpy.ops.object.mode_set(mode='OBJECT'); s.cols['mechanism'].is_visible = False
        for pb in o.pose.bones: pb.rotation_mode = 'QUATERNION'
    def pb(s, n): return s.ob.pose.bones[n]
    def con(s, bone, typ, target=None, **k):
        c = s.pb(bone).constraints.new(typ)
        if target: c.target = s.ob; c.subtarget = target
        drv = k.pop('drive', None)
        for a, v in k.items(): setattr(c, a, v)
        if drv: s.drive(c, 'influence', drv)
        return c
    def prop(s, bone, name, val, lo, hi, desc=''):
        pb = s.pb(bone); pb[name] = val; pb.id_properties_ui(name).update(min=lo, max=hi, soft_min=lo, soft_max=hi, description=desc, default=val); pb.property_overridable_library_set(f'["{name}"]', True)
    def drive(s, owner, path, expr, idx=-1):
        """expr uses {bone:prop} placeholders"""
        import re
        f = owner.driver_add(path, idx) if idx >= 0 else owner.driver_add(path); d = f.driver; d.type = 'SCRIPTED'; seen = {}
        def sub(m):
            k = m.group(1); 
            if k not in seen:
                v = d.variables.new(); v.name = 'v%d' % len(seen); b, p = k.split(':'); v.type = 'SINGLE_PROP'; v.targets[0].id = s.ob; v.targets[0].data_path = f'pose.bones["{b}"]["{p}"]'; seen[k] = v.name
            return seen[k]
        d.expression = re.sub(r'\{([^}]+)\}', sub, expr)
        for m in list(f.modifiers): f.modifiers.remove(m)
        return f

def pole_angle(base, ik, pole):
    n = (ik.tail_local - base.head_local).cross(pole - base.head_local); proj = n.cross(base.tail_local - base.head_local); x = base.x_axis.copy() if False else (base.matrix_local.to_3x3() @ Vector((1, 0, 0))); ax = base.tail_local - base.head_local
    a = x.angle(proj); return -a if x.cross(proj).angle(ax) < 1 else a

def in_plane(a, m, b, dist):
    """pole rest position exactly in the plane of the bent limb, so the middle joint always points at its pole (needed for exact IK/FK matching)"""
    a, m, b = map(np.asarray, (a, m, b)); u = (b - a) / np.linalg.norm(b - a); d = (m - a) - u * ((m - a) @ u); return m + d / np.linalg.norm(d) * dist

def build(coll, skel):
    R = RigBuilder(coll); M = R.map
    # ---- body
    R.wld('c_global', None, (0, 0, 0), .30); R.wld('c_root', 'c_global', (0, 0, 0), .22); R.org('o_root', 'root', 'c_root'); R.wld(SETTINGS, 'c_root', (0, -36, 196), .05); M['root'] = 'o_root'
    R.wld('c_cog', 'c_root', B['pelvis']['head'], .16); R.wld('c_pelvis', 'c_cog', B['spine_01']['head'], .12); R.org('o_pelvis', 'pelvis', 'c_pelvis'); M['pelvis'] = 'o_pelvis'
    R.wld('c_torso', 'c_cog', (0, -1.5, 124), .14); prev = 'c_cog'
    for i in range(1, 5):
        n = f'spine_0{i}'; R.wld('m_' + n, prev, B[n]['head'], .05, 'mechanism'); R.wld('c_' + n, 'm_' + n, B[n]['head'], .10); R.org('o_' + n, n, 'c_' + n); M[n] = 'o_' + n; prev = 'c_' + n
    chest = 'c_spine_04'
    R.wld('c_neck', chest, B['neck_01']['head'], .08); R.wld('m_neck_01', chest, B['neck_01']['head'], .05, 'mechanism'); R.org('o_neck_01', 'neck_01', 'm_neck_01'); R.wld('m_neck_02', 'm_neck_01', B['neck_02']['head'], .05, 'mechanism'); R.org('o_neck_02', 'neck_02', 'm_neck_02'); M['neck_01'] = 'o_neck_01'; M['neck_02'] = 'o_neck_02'
    R.wld('m_head_space', 'm_neck_02', B['head']['head'], .05, 'mechanism'); R.wld('c_head', 'm_head_space', B['head']['head'], .12); R.org('o_head', 'head', 'c_head'); M['head'] = 'o_head'
    # ---- face bones
    R.wld('m_jaw', 'o_head', B['jaw']['head'], .05, 'mechanism'); R.wld('c_jaw', 'm_jaw', B['jaw']['head'], .05, 'face'); R.org('o_jaw', 'jaw', 'c_jaw'); M['jaw'] = 'o_jaw'; prev = 'o_jaw'
    for i in (1, 2, 3): R.org(f'm_tongue_0{i}', f'tongue_0{i}', prev); R.org(f'c_tongue_0{i}', f'tongue_0{i}', f'm_tongue_0{i}', 'face'); prev = f'c_tongue_0{i}'; M[f'tongue_0{i}'] = prev
    R.wld('c_eyes', 'o_head', SK.H(0, 14, 0), .05, 'face'); R.wld('c_look', 'c_root', SK.H(0, 160, 0), .10, 'face'); R.wld('c_face', 'o_head', SK.H(15, 4, 2), .04, 'face')
    for s in '_l', '_r':
        e = B['eye' + s]['head']; R.org('m_eye_aim' + s, 'eye' + s, 'o_head'); R.wld('c_eye' + s, 'm_eye_aim' + s, e, .035, 'face'); R.org('o_eye' + s, 'eye' + s, 'c_eye' + s); M['eye' + s] = 'o_eye' + s
    # ---- arms
    for s in '_l', '_r':
        q = lambda n: B[n + s]
        R.wld('c_clavicle' + s, chest, q('clavicle')['head'], .07, 'arms'); R.org('o_clavicle' + s, 'clavicle' + s, 'c_clavicle' + s); M['clavicle' + s] = 'o_clavicle' + s; cl = 'o_clavicle' + s
        R.org('c_upperarm_fk' + s, 'upperarm' + s, cl, 'arms'); R.org('c_lowerarm_fk' + s, 'lowerarm' + s, 'c_upperarm_fk' + s, 'arms'); R.org('c_hand_fk' + s, 'hand' + s, 'c_lowerarm_fk' + s, 'arms')
        R.org('m_hand_space' + s, 'hand' + s, None); R.org('c_hand_ik' + s, 'hand' + s, 'm_hand_space' + s, 'arms')
        sg = 1 if s == '_l' else -1; el = q('lowerarm')['head']; R.wld('c_elbow_pole' + s, chest, in_plane(q('upperarm')['head'], el, q('hand')['head'], 46.0), .05, 'arms')
        R.org('m_upperarm_ik' + s, 'upperarm' + s, cl); R.org('m_lowerarm_ik' + s, 'lowerarm' + s, 'm_upperarm_ik' + s); R.org('m_hand_ik' + s, 'hand' + s, 'm_lowerarm_ik' + s)
        R.org('o_upperarm' + s, 'upperarm' + s, cl); R.org('o_lowerarm' + s, 'lowerarm' + s, 'o_upperarm' + s); R.org('o_hand' + s, 'hand' + s, 'o_lowerarm' + s)
        for b in ('upperarm', 'lowerarm', 'hand'): M[b + s] = 'o_' + b + s
        R.org('m_uarm_noroll' + s, 'upperarm' + s, cl); R.org('o_upperarm_twist_01' + s, 'upperarm_twist_01' + s, 'o_upperarm' + s); R.org('o_upperarm_twist_02' + s, 'upperarm_twist_02' + s, 'o_upperarm' + s)
        w, e = q('hand')['head'], q('lowerarm')['head']; R.raw('m_hand_roll' + s, 'o_hand' + s, bl(w), bl(w + (w - e) * .4), dirb(q('lowerarm')['z']))
        R.org('o_lowerarm_twist_01' + s, 'lowerarm_twist_01' + s, 'o_lowerarm' + s); R.org('o_lowerarm_twist_02' + s, 'lowerarm_twist_02' + s, 'o_lowerarm' + s)
        for b in ('upperarm_twist_01', 'upperarm_twist_02', 'lowerarm_twist_01', 'lowerarm_twist_02'): M[b + s] = 'o_' + b + s
        # half-rotation helpers
        R.org('m_elbow_half' + s, 'lowerarm' + s, 'o_upperarm' + s); R.org('o_elbow_corr' + s, 'elbow_corr' + s, 'm_elbow_half' + s); R.org('m_shoulder_half' + s, 'upperarm' + s, cl); R.org('o_shoulder_corr' + s, 'shoulder_corr' + s, 'm_shoulder_half' + s); M['elbow_corr' + s] = 'o_elbow_corr' + s; M['shoulder_corr' + s] = 'o_shoulder_corr' + s
        # fingers
        hp = q('hand')['tail']; R.wld('c_fingers' + s, 'o_hand' + s, hp + np.array([sg * 7.0, 0, 7.0]), .035, 'hands')
        for f in FINGERS:
            prev = 'o_hand' + s
            for i in (1, 2, 3): n = f'{f}_0{i}{s}'; R.org('m_' + n, n, prev); R.org('c_' + n, n, 'm_' + n, 'hands'); prev = 'c_' + n; M[n] = prev
    # ---- legs
    for s in '_l', '_r':
        q = lambda n: B[n + s]; sg = 1 if s == '_l' else -1; an, bp = q('foot')['head'], q('ball')['head']; fy = math.radians(SK.FOOT_YAW); fwd = np.array([sg * math.sin(fy), math.cos(fy), 0]); lat = np.array([1.0, 0, 0])
        R.wld('c_foot_ik' + s, 'c_root', (an[0], an[1], 0), .16, 'legs'); yaw = Vector((-fwd[0], fwd[1], 0)); back = Vector((-fwd[0], fwd[1], 0)); zz = Vector((0, 0, 1))
        hl = np.array([an[0], an[1], 0]) - fwd * 7.4; tl = np.array([bp[0], bp[1], 0]) + fwd * 9.4; bb = np.array([bp[0], bp[1], bp[2]]); piv = lambda n, p, x: R.raw(n, p, bl(x), bl(x) + back * .05, zz)
        piv('m_bank' + s, 'c_foot_ik' + s, np.array([bp[0], bp[1], 0])); piv('m_heel' + s, 'm_bank' + s, hl); piv('m_toe' + s, 'm_heel' + s, tl); piv('m_ball' + s, 'm_toe' + s, bb); piv('m_ankle' + s, 'm_ball' + s, an); piv('c_toe' + s, 'm_toe' + s, bb)
        R.spec[-1] = R.spec[-1][:5] + ('legs',)
        R.wld('m_knee_space' + s, 'c_root', (an[0], an[1], 0), .05, 'mechanism'); kn = q('calf')['head']; R.wld('c_knee_pole' + s, 'm_knee_space' + s, in_plane(q('thigh')['head'], kn, an, 55.0), .05, 'legs')
        for b in ('thigh', 'calf', 'foot', 'ball'):
            pr = {'thigh': 'o_pelvis', 'calf': 'thigh', 'foot': 'calf', 'ball': 'foot'}[b]
            R.org(f'c_{b}_fk{s}', b + s, 'o_pelvis' if b == 'thigh' else f'c_{pr}_fk{s}', 'legs'); R.org(f'o_{b}{s}', b + s, 'o_pelvis' if b == 'thigh' else f'o_{pr}{s}'); M[b + s] = f'o_{b}{s}'
        R.org('m_thigh_ik' + s, 'thigh' + s, 'o_pelvis'); R.org('m_calf_ik' + s, 'calf' + s, 'm_thigh_ik' + s); R.org('m_foot_ik' + s, 'foot' + s, 'm_ankle' + s); R.org('m_ball_ik' + s, 'ball' + s, 'c_toe' + s)
        R.org('m_thigh_noroll' + s, 'thigh' + s, 'o_pelvis'); R.org('o_thigh_twist_01' + s, 'thigh_twist_01' + s, 'o_thigh' + s); k = q('calf')['head']; R.raw('m_foot_roll' + s, 'o_foot' + s, bl(an), bl(an + (an - k) * .3), dirb(q('calf')['z'])); R.org('o_calf_twist_01' + s, 'calf_twist_01' + s, 'o_calf' + s)
        R.org('m_knee_half' + s, 'calf' + s, 'o_thigh' + s); R.org('o_knee_corr' + s, 'knee_corr' + s, 'm_knee_half' + s); R.org('m_hip_half' + s, 'thigh' + s, 'o_pelvis'); R.org('o_hip_corr' + s, 'hip_corr' + s, 'm_hip_half' + s)
        for b in ('thigh_twist_01', 'calf_twist_01', 'knee_corr', 'hip_corr'): M[b + s] = 'o_' + b + s
    # ---- props / secondary
    R.org('o_pauldron_r', 'pauldron_r', 'm_shoulder_half_r'); M['pauldron_r'] = 'o_pauldron_r'
    R.org('c_emitter_r', 'emitter_r', 'o_lowerarm_twist_02_r', 'props'); M['emitter_r'] = 'c_emitter_r'
    R.org('m_cell_space', 'cell', None); R.org('c_cell', 'cell', 'm_cell_space', 'props'); M['cell'] = 'c_cell'
    R.org('m_blade_01_r', 'blade_01_r', 'o_lowerarm_r'); R.org('c_blade_01_r', 'blade_01_r', 'm_blade_01_r', 'props'); R.org('m_blade_02_r', 'blade_02_r', 'c_blade_01_r'); R.org('c_blade_02_r', 'blade_02_r', 'm_blade_02_r', 'props'); M['blade_01_r'] = 'c_blade_01_r'; M['blade_02_r'] = 'c_blade_02_r'
    R.org('m_beacon_space', 'beacon', None); R.org('c_beacon', 'beacon', 'm_beacon_space', 'props'); M['beacon'] = 'c_beacon'
    for k, p in (('hair', 'o_head'), ('strap', 'o_pelvis')):
        for i in (1, 2, 3): R.org(f'c_{k}_0{i}', f'{k}_0{i}', p, 'secondary'); p = f'c_{k}_0{i}'; M[f'{k}_0{i}'] = p
    R.make(); o = R.ob; pb = R.pb
    # ================================================================ properties
    P = lambda n, v, lo, hi, d='': R.prop(SETTINGS, n, v, lo, hi, d)
    for s in ('l', 'r'): P('arm_ik_' + s, 0.0, 0, 1, '0 = FK, 1 = IK'); P('leg_ik_' + s, 1.0, 0, 1, '0 = FK, 1 = IK'); P('hand_space_' + s, 0, 0, 5 if s == 'l' else 3, 'IK hand parent: 0 root, 1 chest, 2 cog, 3 head' + (', 4 right emitter, 5 right hand' if s == 'l' else ''))
    P('head_follow', 1.0, 0, 1, '1 = head follows neck/chest, 0 = keeps root orientation'); P('eye_track', 0.0, 0, 1, 'eyes aim at c_look'); P('look_head', 0.0, 0, 1, 'head aims at c_look'); P('blade', 0.0, 0, 1, 'blade extension'); P('cell_space', 0, 0, 2, '0 emitter socket, 1 left hand, 2 root'); P('beacon_space', 0, 0, 2, '0 belt dock, 1 left hand, 2 root/ground')
    for s in '_l', '_r':
        for f in FINGERS: R.prop('c_fingers' + s, 'curl_' + f, 0.0, -.4, 1.1, '0 = relaxed rest, 1 = closed')
        R.prop('c_fingers' + s, 'spread', 0.0, -1, 1, 'finger spread'); R.prop('c_fingers' + s, 'thumb_opp', 0.0, -1, 1, 'thumb opposition across the palm')
        c = 'c_foot_ik' + s
        for n, lo, hi, d in (('roll', -60, 90, 'negative = heel pivot (toe up), positive = ball then toe-tip roll'), ('toe_tip', 0, 80, 'extra roll about the toe tip'), ('heel_twist', -90, 90, 'yaw about the heel'), ('ball_twist', -90, 90, 'yaw about the ball'), ('bank', -45, 45, 'side bank'), ('ankle_pitch', -80, 80, 'free ankle pitch')): R.prop(c, n, 0.0, lo, hi, d)
    import mr_face as FC
    for n in FC.SHAPES: R.prop('c_face', n, 0.0, 0, 1, 'morph ' + n)
    for n, d in (('jaw', 'jaw opening'), ('tongue_up', 'tongue tip up'), ('tongue_out', 'tongue forward'), ('tongue_back', 'tongue back raised')): R.prop('c_face', n, 0.0, 0, 1, d)
    pb('m_jaw').rotation_mode = 'XYZ'; R.drive(pb('m_jaw'), 'rotation_euler', 'radians(%g*{c_face:jaw})' % FC.JAW_MAX, 0)
    for i, u in ((1, 14), (2, 20), (3, 22)):
        m = pb(f'm_tongue_0{i}'); m.rotation_mode = 'XYZ'; R.drive(m, 'rotation_euler', 'radians(%g*{c_face:tongue_up}%s)' % (u, '+%g*{c_face:tongue_back}' % (16 if i == 1 else -20) if i < 3 else ''), 0)
    R.drive(pb('m_tongue_01'), 'location', '.0115*{c_face:tongue_out}-.011*{c_face:tongue_back}', 1)
    # ================================================================ constraints: body
    for i in range(1, 5): R.con(f'm_spine_0{i}', 'COPY_ROTATION', 'c_torso', influence=.25, target_space='LOCAL', owner_space='LOCAL')
    for n in ('m_neck_01', 'm_neck_02'): R.con(n, 'COPY_ROTATION', 'c_neck', influence=.5, target_space='LOCAL', owner_space='LOCAL')
    R.con('m_head_space', 'COPY_ROTATION', 'c_root', drive='1-{%s:head_follow}' % SETTINGS)
    c = R.con('m_head_space', 'DAMPED_TRACK', 'c_look', track_axis='TRACK_NEGATIVE_Y', drive='{%s:look_head}' % SETTINGS)
    for s in '_l', '_r':
        c = R.con('m_eye_aim' + s, 'DAMPED_TRACK', 'c_look', track_axis='TRACK_Y', drive='{%s:eye_track}' % SETTINGS); R.con('c_eye' + s, 'COPY_ROTATION', 'c_eyes', target_space='LOCAL', owner_space='LOCAL', mix_mode='BEFORE')
    # ---- arms
    for s in '_l', '_r':
        k = s[1]; IK = '{%s:arm_ik_%s}' % (SETTINGS, k); hs = '{%s:hand_space_%s}' % (SETTINGS, k)
        c = R.con('m_hand_space' + s, 'ARMATURE'); tg = ['c_root', chest, 'c_cog', 'o_head'] + (['c_emitter_r', 'o_hand_r'] if s == '_l' else [])
        for i, t in enumerate(tg): x = c.targets.new(); x.target = o; x.subtarget = t; R.drive(x, 'weight', f'{hs} == {i}')
        c = R.con('m_lowerarm_ik' + s, 'IK', 'c_hand_ik' + s, chain_count=2, use_stretch=False, iterations=60); c.pole_target = o; c.pole_subtarget = 'c_elbow_pole' + s; bn = o.data.bones; c.pole_angle = pole_angle(bn['m_upperarm_ik' + s], bn['m_lowerarm_ik' + s], bn['c_elbow_pole' + s].head_local)
        R.con('m_hand_ik' + s, 'COPY_ROTATION', 'c_hand_ik' + s)
        for b in ('upperarm', 'lowerarm', 'hand'): R.con(f'o_{b}{s}', 'COPY_ROTATION', f'c_{b}_fk{s}', name='FK'); R.con(f'o_{b}{s}', 'COPY_ROTATION', f'm_{b}_ik{s}', name='IK', drive=IK)
        R.con('m_uarm_noroll' + s, 'DAMPED_TRACK', 'o_lowerarm' + s, track_axis='TRACK_Y'); R.con('o_upperarm_twist_01' + s, 'COPY_ROTATION', 'm_uarm_noroll' + s, influence=1.0); R.con('o_upperarm_twist_02' + s, 'COPY_ROTATION', 'm_uarm_noroll' + s, influence=.5)
        R.con('m_hand_roll' + s, 'DAMPED_TRACK', 'o_lowerarm' + s, track_axis='TRACK_NEGATIVE_Y'); R.con('o_lowerarm_twist_01' + s, 'COPY_ROTATION', 'm_hand_roll' + s, influence=.5); R.con('o_lowerarm_twist_02' + s, 'COPY_ROTATION', 'm_hand_roll' + s, influence=1.0)
        R.con('m_elbow_half' + s, 'COPY_ROTATION', 'o_lowerarm' + s, influence=.5); R.con('m_shoulder_half' + s, 'COPY_ROTATION', 'm_uarm_noroll' + s, influence=.5)
        F = 'c_fingers' + s; A = dict(thumb=(18, 40, 62), index=(74, 88, 58), middle=(76, 90, 60), ring=(78, 92, 60), pinky=(80, 92, 60)); SP = dict(index=11, middle=3, ring=-6, pinky=-14)
        sg = 1 if s == '_l' else -1
        for f in FINGERS:
            for i in (1, 2, 3):
                m = pb(f'm_{f}_0{i}{s}'); m.rotation_mode = 'XYZ'; R.drive(m, 'rotation_euler', '-radians(%g*{%s:curl_%s})' % (A[f][i - 1], F, f), 0)
                if i == 1 and f != 'thumb': R.drive(m, 'rotation_euler', '%g*radians(%g*{%s:spread})*(1-.8*clamp({%s:curl_%s},0,1))' % (sg, SP[f], F, F, f), 2)
                if i == 1 and f == 'thumb': R.drive(m, 'rotation_euler', '%g*radians(14*{%s:spread})' % (sg, F), 2); R.drive(m, 'rotation_euler', '%g*radians(-38*{%s:thumb_opp})' % (sg, F), 1)
    # ---- legs
    for s in '_l', '_r':
        k = s[1]; IK = '{%s:leg_ik_%s}' % (SETTINGS, k); c = 'c_foot_ik' + s; sg = 1 if s == '_l' else -1
        for n in ('m_bank', 'm_heel', 'm_toe', 'm_ball', 'm_ankle'): pb(n + s).rotation_mode = 'XYZ'
        R.drive(pb('m_bank' + s), 'rotation_euler', 'radians({%s:bank})' % c, 1); R.drive(pb('m_bank' + s), 'rotation_euler', 'radians({%s:ball_twist})' % c, 2)
        R.drive(pb('m_heel' + s), 'rotation_euler', 'radians(min({%s:roll},0))' % c, 0); R.drive(pb('m_heel' + s), 'rotation_euler', 'radians({%s:heel_twist})' % c, 2)
        R.drive(pb('m_ball' + s), 'rotation_euler', 'radians(clamp({%s:roll},0,48))' % c, 0); R.drive(pb('m_toe' + s), 'rotation_euler', 'radians(max({%s:roll}-48,0)+{%s:toe_tip})' % (c, c), 0); R.drive(pb('m_ankle' + s), 'rotation_euler', 'radians({%s:ankle_pitch})' % c, 0)
        R.con('m_knee_space' + s, 'COPY_LOCATION', c); R.con('m_knee_space' + s, 'COPY_ROTATION', c, use_x=False, use_y=False)
        q = R.con('m_calf_ik' + s, 'IK', 'm_ankle' + s, chain_count=2, use_stretch=False, iterations=60); q.pole_target = o; q.pole_subtarget = 'c_knee_pole' + s; bn = o.data.bones; q.pole_angle = pole_angle(bn['m_thigh_ik' + s], bn['m_calf_ik' + s], bn['c_knee_pole' + s].head_local)
        for b in ('thigh', 'calf', 'foot', 'ball'): R.con(f'o_{b}{s}', 'COPY_ROTATION', f'c_{b}_fk{s}', name='FK'); R.con(f'o_{b}{s}', 'COPY_ROTATION', f'm_{b}_ik{s}', name='IK', drive=IK)
        R.con('m_thigh_noroll' + s, 'DAMPED_TRACK', 'o_calf' + s, track_axis='TRACK_Y'); R.con('o_thigh_twist_01' + s, 'COPY_ROTATION', 'm_thigh_noroll' + s, influence=.85)
        R.con('m_foot_roll' + s, 'DAMPED_TRACK', 'o_calf' + s, track_axis='TRACK_NEGATIVE_Y'); R.con('o_calf_twist_01' + s, 'COPY_ROTATION', 'm_foot_roll' + s, influence=.6)
        R.con('m_knee_half' + s, 'COPY_ROTATION', 'o_calf' + s, influence=.5); R.con('m_hip_half' + s, 'COPY_ROTATION', 'm_thigh_noroll' + s, influence=.5)
    # ---- props
    for m, tg, pr in (('m_cell_space', ('c_emitter_r', 'o_hand_l', 'c_root'), 'cell_space'), ('m_beacon_space', ('o_pelvis', 'o_hand_l', 'c_root'), 'beacon_space')):
        c = R.con(m, 'ARMATURE')
        for i, t in enumerate(tg): x = c.targets.new(); x.target = o; x.subtarget = t; R.drive(x, 'weight', '{%s:%s} == %d' % (SETTINGS, pr, i))
    R.drive(pb('m_blade_01_r'), 'location', '.170*{%s:blade}' % SETTINGS, 1); R.drive(pb('m_blade_02_r'), 'location', '.165*{%s:blade}' % SETTINGS, 1)
    # ================================================================ export skeleton follows the rig
    for n in B:
        c = skel.pose.bones[n].constraints.new('COPY_TRANSFORMS'); c.name = 'follow rig'; c.target = o; c.subtarget = M[n]
    o['export_map'] = json.dumps(M); o.data.relation_line_position = 'HEAD'; return R

# ================================================================ widgets
def widgets(R):
    col = bpy.data.collections.new('WGT_shapes'); bpy.context.scene.collection.children.link(col); col.hide_render = True; col.hide_viewport = True
    def me(n, V, E): m = bpy.data.meshes.new('WGT_' + n); m.from_pydata(V, E, []); ob = bpy.data.objects.new('WGT_' + n, m); col.objects.link(ob); return ob
    n = 24; circ = [(math.cos(i * 2 * math.pi / n), math.sin(i * 2 * math.pi / n)) for i in range(n)]; ce = [(i, (i + 1) % n) for i in range(n)]
    W = dict(circz=me('circle_z', [(x, y, 0) for x, y in circ], ce), circy=me('circle_y', [(x, 0, y) for x, y in circ], ce), sq=me('square', [(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0)], [(0, 1), (1, 2), (2, 3), (3, 0)]),
      cube=me('cube', [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], [(0, 1), (0, 2), (0, 4), (1, 3), (1, 5), (2, 3), (2, 6), (3, 7), (4, 5), (4, 6), (5, 7), (6, 7)]),
      ball=me('ball', [(x, y, 0) for x, y in circ] + [(x, 0, y) for x, y in circ] + [(0, x, y) for x, y in circ], [(a + k * n, b + k * n) for k in range(3) for a, b in ce]),
      root=me('root', [(x, y, 0) for x, y in circ] + [(-.25, -1.05, 0), (.25, -1.05, 0), (0, -1.45, 0)], ce + [(n, n + 1), (n + 1, n + 2), (n + 2, n)]), gear=me('gear', [(x * (1.0 if i % 4 < 2 else .72), 0, y * (1.0 if i % 4 < 2 else .72)) for i, (x, y) in enumerate(circ)], ce),
      foot=me('foot', [(-.42, .62, 0), (.42, .62, 0), (.52, -1.0, 0), (.30, -1.75, 0), (-.30, -1.75, 0), (-.52, -1.0, 0)], [(i, (i + 1) % 6) for i in range(6)]))
    def st(pat, w, s, t=(0, 0, 0), r=(0, 0, 0), thm=None):
        for pb in R.ob.pose.bones:
            if (pb.name == pat) or (pat.endswith('*') and pb.name.startswith(pat[:-1])):
                pb.custom_shape = W[w]; pb.use_custom_shape_bone_size = False; pb.custom_shape_scale_xyz = (s, s, s) if not isinstance(s, tuple) else s; pb.custom_shape_translation = t; pb.custom_shape_rotation_euler = r; pb.custom_shape_wire_width = 2.0
                pb.color.palette = thm or ('THEME04' if pb.name.endswith('_l') else 'THEME01' if pb.name.endswith('_r') else 'THEME09')
    st('c_global', 'root', .55, thm='THEME02'); st('c_root', 'root', .40); st('c_settings', 'gear', .045, thm='THEME03'); st('c_cog', 'circz', .26, thm='THEME03'); st('c_pelvis', 'sq', .21); st('c_torso', 'circz', .25, thm='THEME03')
    for i in range(1, 5): st(f'c_spine_0{i}', 'circz', .185)
    st('c_neck', 'circz', .095); st('c_head', 'circz', .15, (0, 0, .13)); st('c_jaw', 'sq', (.03, .02, .02), (0, -.085, -.075)); st('c_eyes', 'sq', (.06, .001, .02), r=(1.5708, 0, 0)); st('c_eye_*', 'circy', .017, (0, -.10, 0)); st('c_look', 'ball', .05); st('c_face', 'gear', .03, thm='THEME03'); st('c_tongue*', 'circy', .014)
    st('c_clavicle*', 'ball', .035); st('c_upperarm_fk*', 'circy', .075, (0, .10, 0)); st('c_lowerarm_fk*', 'circy', .062, (0, .08, 0)); st('c_hand_fk*', 'circy', .055, (0, .03, 0)); st('c_hand_ik*', 'cube', (.05, .06, .025), (0, .05, 0)); st('c_elbow_pole*', 'ball', .025); st('c_fingers*', 'gear', .022, thm='THEME03')
    for f in FINGERS: st(f'c_{f}_0*', 'circy', .013, (0, .012, 0))
    st('c_foot_ik*', 'foot', .125, (0, 0, .002)); st('c_toe*', 'circy', .05, (0, -.03, .01)); st('c_knee_pole*', 'ball', .03); st('c_thigh_fk*', 'circy', .11, (0, .18, 0)); st('c_calf_fk*', 'circy', .085, (0, .16, 0)); st('c_foot_fk*', 'circy', .06, (0, .08, 0)); st('c_ball_fk*', 'circy', .05, (0, .03, 0))
    st('c_emitter_r', 'cube', (.028, .06, .02), (0, .03, .01)); st('c_cell', 'ball', .03); st('c_blade*', 'sq', (.02, .1, .1), (0, .1, 0)); st('c_beacon', 'cube', .045); st('c_hair*', 'circy', .03); st('c_strap*', 'circy', .025)

def reset_pose(rig):
    for pb in rig.pose.bones:
        pb.matrix_basis.identity(); pb.location = (0, 0, 0); pb.scale = (1, 1, 1); pb.rotation_quaternion = (1, 0, 0, 0); pb.rotation_euler = (0, 0, 0)
        for k in pb.keys():
            try: pb[k] = type(pb[k])(pb.id_properties_ui(k).as_dict().get('default', 0))
            except Exception: pass
