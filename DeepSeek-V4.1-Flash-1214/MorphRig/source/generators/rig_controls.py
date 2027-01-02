"""MORPHRIG Operative — animator rig controls (Blender 5.x).

HOW TO USE
----------
Open `source/Operative.blend`, switch the Scripting workspace, select the text
block `rig_controls.py` and press Run Script (Alt+P).  A sidebar panel
`MORPHRIG Rig` appears in the 3D Viewport (press N).  The same operators are
available through `bpy.ops.morphrig.*` and the helper functions below can be
imported by other scripts (for example the rebake / export tools).

Design summary
--------------
* Deform skeleton: `Operative_Rig` (root + pelvis + spine + limbs + fingers +
  eyes + jaw + hair chain + prop sockets, 67 deform bones).  All 96 delivered
  actions key these deform bones directly (quaternion rotations, 30 FPS) so
  they export cleanly to FBX and Unreal without live constraints.
* Control layer (non-deforming bones, never exported): `ik_hand.L/R`,
  `pole_elbow.L/R`, `ik_foot.L/R`, `foot_roll.L/R`, `heel_pivot.L/R`,
  `ball_pivot.L/R`, `pole_knee.L/R`, `lookat_target`, `hand_ctrl.L/R`.
* Rig custom properties (stored on `Operative_Rig`):
    ik_arm_L / ik_arm_R     0 = FK (baked default), 1 = IK arm chain
    ik_leg_L / ik_leg_R     0 = FK, 1 = IK leg chain
    global_scale            0.1..10, scales the whole character about root
    eye_lookat              0..1, eyes track `lookat_target` bone
    twist_correction        0..1, distributes arm twist to twist bones
    secondary_strength      0..2, multiplier used by the hair lag simulator
    finger_curl_L/R         0..1, finger curl slider for the apply operator
    finger_spread_L/R       0..1, finger spread slider for the apply operator
* All FK/IK switching operators preserve the current visual pose (pose
  matching), so turning IK on/off never pops the hand or foot.
"""

import bpy
import math
from mathutils import Vector, Matrix, Quaternion

RIG_NAME = 'Operative_Rig'

DEFAULT_PROPS = {
    'ik_arm_L': 0.0, 'ik_arm_R': 0.0,
    'ik_leg_L': 0.0, 'ik_leg_R': 0.0,
    'global_scale': 1.0,
    'lookat_weight': 0.0,
    'eye_lookat': 0.0,
    'secondary_strength': 1.0,
    'twist_correction': 0.0,
    'finger_curl_L': 0.0, 'finger_curl_R': 0.0,
    'finger_spread_L': 0.0, 'finger_spread_R': 0.0,
    'hair_secondary_bake': 0.0,
}

ARM_BONES = {
    'fk': ['upperarm.{s}', 'lowerarm.{s}', 'hand.{s}'],
    'controls': ['ik_hand.{s}', 'pole_elbow.{s}'],
}
LEG_BONES = {
    'fk': ['thigh.{s}', 'calf.{s}', 'foot.{s}', 'toe.{s}'],
    'controls': ['ik_foot.{s}', 'foot_roll.{s}', 'pole_knee.{s}'],
}
FINGERS = ['index', 'middle', 'ring', 'pinky', 'thumb']


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------
def get_rig(context=None):
    """Return the Operative armature object (raises a clear error if missing)."""
    if context is not None and getattr(context, 'object', None) is not None:
        ob = context.object
        if ob.type == 'ARMATURE' and ob.name.startswith('Operative_Rig'):
            return ob
        if ob.parent and ob.parent.type == 'ARMATURE':
            return ob.parent
    rig = bpy.data.objects.get(RIG_NAME)
    if rig is None:
        for ob in bpy.data.objects:
            if ob.type == 'ARMATURE' and ob.name.startswith('Operative_Rig'):
                rig = ob
                break
    if rig is None:
        raise RuntimeError('Operative_Rig armature not found in this .blend')
    return rig


def _update():
    try:
        bpy.context.view_layer.update()
    except Exception:
        pass


def ensure_props(rig):
    """Create any missing control properties with their documented defaults."""
    for key, val in DEFAULT_PROPS.items():
        if key not in rig.keys():
            rig[key] = val
        try:
            if key.startswith('ik_'):
                rng = (0.0, 0.0, 1.0)
            elif key == 'global_scale':
                rng = (1.0, 0.1, 10.0)
            elif key == 'secondary_strength':
                rng = (1.0, 0.0, 2.0)
            else:
                rng = (0.0, 0.0, 1.0)
            ui = rig.id_properties_ui(key)
            ui.update(min=rng[1], max=rng[2], soft_min=rng[1], soft_max=rng[2],
                      description=key)
        except Exception:
            pass
        try:
            rig.property_overridable_library_set(f'["{key}"]', False)
        except Exception:
            pass


def _set_prop(rig, key, value):
    rig[key] = value
    rig.update_tag()
    _update()


def reset_pose(rig=None, clear_action=True, reset_props=True):
    """Reset the character to its clean rest pose.

    Clears every pose-bone transform, restores the custom-property defaults
    (FK mode, global_scale = 1, eye look-at off) and optionally unassigns the
    active action so the rest pose stays visible.  The action itself is kept
    in bpy.data.actions.
    """
    rig = rig or get_rig()
    if rig.mode != 'OBJECT':
        bpy.context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode='OBJECT')
    if clear_action and rig.animation_data:
        rig.animation_data.action = None
    for pb in rig.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)
    if reset_props:
        for key, val in DEFAULT_PROPS.items():
            rig[key] = val
    rig.update_tag()
    _update()


# ---------------------------------------------------------------------------
# IK / FK switching with pose matching
# ---------------------------------------------------------------------------
def _set_bone_loc(rig, name, pos):
    pb = rig.pose.bones[name]
    m = pb.matrix.copy()
    m.translation = Vector(pos)
    pb.matrix = m


def _capture(rig, names):
    return {n: rig.pose.bones[n].matrix.copy() for n in names}


def _restore_matrices(rig, mats):
    """Set FK bones so their evaluated pose equals `mats` (exact, no popping).

    Parents are resolved from the captured set first, remaining parents from
    the current evaluated pose; matrix_basis is computed analytically so no
    intermediate depsgraph updates are required.
    """
    for n in _order_chain(rig, mats.keys()):
        bone = rig.data.bones[n]
        if bone.parent is not None:
            parent_mat = mats.get(bone.parent.name, rig.pose.bones[bone.parent.name].matrix)
            base = parent_mat @ (bone.parent.matrix_local.inverted() @ bone.matrix_local)
        else:
            base = bone.matrix_local
        basis = base.inverted() @ mats[n]
        loc, rot, scl = basis.decompose()
        pb = rig.pose.bones[n]
        pb.location = loc
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = rot
        pb.scale = scl
    _update()


def _order_chain(rig, names):
    names = set(names)
    ordered = []
    def depth(b):
        d = 0
        while b.parent is not None:
            d += 1
            b = b.parent
        return d
    for n in sorted(names, key=lambda x: depth(rig.data.bones[x])):
        ordered.append(n)
    return ordered


def arm_fk_to_ik(rig, side):
    """Bake current FK arm pose into IK targets, then enable IK (no pop)."""
    rig = rig or get_rig()
    _update()
    upper = rig.pose.bones[f'upperarm.{side}']
    lower = rig.pose.bones[f'lowerarm.{side}']
    hand = rig.pose.bones[f'hand.{side}']
    ikh = rig.pose.bones[f'ik_hand.{side}']
    pole = rig.pose.bones[f'pole_elbow.{side}']
    _set_bone_loc(rig, f'ik_hand.{side}', hand.head.copy())
    ikh.rotation_mode = 'QUATERNION'
    ikh.matrix = hand.matrix.copy()
    # place the elbow pole on the outer side of the current arm plane
    sh, el, wr = upper.head.copy(), lower.head.copy(), hand.head.copy()
    mid = (sh + wr) * 0.5
    out = el - mid
    if out.length < 1e-4:
        out = Vector((0.0, 0.45, 0.0))
    _set_bone_loc(rig, f'pole_elbow.{side}', el + out.normalized() * 0.6)
    _set_prop(rig, f'ik_arm_{side}', 1.0)


def arm_ik_to_fk(rig, side):
    """Bake the evaluated IK arm pose to FK rotations, then disable IK."""
    rig = rig or get_rig()
    _update()
    names = [n.format(s=side) for n in ARM_BONES['fk']]
    mats = _capture(rig, names)
    _set_prop(rig, f'ik_arm_{side}', 0.0)
    _restore_matrices(rig, mats)


def leg_fk_to_ik(rig, side):
    """Bake current FK leg pose into IK foot/foot-roll targets, enable IK."""
    rig = rig or get_rig()
    _update()
    thigh = rig.pose.bones[f'thigh.{side}']
    calf = rig.pose.bones[f'calf.{side}']
    foot = rig.pose.bones[f'foot.{side}']
    ikf = rig.pose.bones[f'ik_foot.{side}']
    roll = rig.pose.bones[f'foot_roll.{side}']
    foot_m = foot.matrix.copy()
    ikf.matrix = foot_m.copy()
    roll.matrix = foot_m.copy()
    # knee pole in front of the knee (-Y is the character's forward axis)
    hip, knee, ankle = thigh.head.copy(), calf.head.copy(), foot.head.copy()
    out = knee - (hip + ankle) * 0.5
    if out.length < 1e-4:
        out = Vector((0.0, -0.45, 0.0))
    _set_bone_loc(rig, f'pole_knee.{side}', knee + out.normalized() * 0.6)
    _set_prop(rig, f'ik_leg_{side}', 1.0)


def leg_ik_to_fk(rig, side):
    """Bake the evaluated IK leg pose to FK rotations, then disable IK."""
    rig = rig or get_rig()
    _update()
    names = [n.format(s=side) for n in LEG_BONES['fk']]
    mats = _capture(rig, names)
    _set_prop(rig, f'ik_leg_{side}', 0.0)
    _restore_matrices(rig, mats)


# ---------------------------------------------------------------------------
# Foot roll / heel-toe pivots
# ---------------------------------------------------------------------------
def foot_roll(rig, side, angle_deg):
    """Roll the planted foot using the ball (heel lift) or heel pivot.

    Positive angle lifts the heel while the ball of the foot stays planted;
    negative angle lifts the toes while the heel stays planted.  Requires IK
    legs; if FK is active the leg is first matched to IK so contact is kept.
    """
    rig = rig or get_rig()
    if rig[f'ik_leg_{side}'] < 0.5:
        leg_fk_to_ik(rig, side)
    _update()
    pivot_name = f'ball_pivot.{side}' if angle_deg >= 0.0 else f'heel_pivot.{side}'
    pivot_before = rig.pose.bones[pivot_name].head.copy()
    roll = rig.pose.bones[f'foot_roll.{side}']
    rot = Matrix.Rotation(math.radians(angle_deg), 4, 'X')
    roll.matrix = Matrix.Translation(pivot_before) @ rot @ Matrix.Translation(-pivot_before) @ roll.matrix
    _update()
    pivot_after = rig.pose.bones[pivot_name].head.copy()
    delta = pivot_before - pivot_after
    if delta.length > 1e-6:
        ikf = rig.pose.bones[f'ik_foot.{side}']
        m = ikf.matrix.copy()
        m.translation += delta
        ikf.matrix = m
        _update()


# ---------------------------------------------------------------------------
# Fingers: curl, spread, individual overrides
# ---------------------------------------------------------------------------
def _world_axis_quat(rig, bone_name, axis_world, angle):
    rest_rot = rig.data.bones[bone_name].matrix_local.to_quaternion()
    axis_local = rest_rot.inverted() @ Vector(axis_world)
    if axis_local.length < 1e-6:
        return Quaternion((1, 0, 0, 0))
    return Quaternion(axis_local.normalized(), angle)


def apply_fingers(rig, side='L', curl=0.0, spread=0.0, individual=None, absolute=True):
    """Pose fingers for a side.

    curl 0..1   : curl all fingers (3 joints, up to ~70 deg per joint)
    spread 0..1 : fan fingers apart around the palm normal
    individual  : optional dict finger -> extra curl delta in radians
    absolute    : if True (default) replaces the finger rotations; if False
                  multiplies the existing pose (useful for layered gestures).
    """
    rig = rig or get_rig()
    s = 1.0 if side == 'L' else -1.0
    individual = individual or {}
    for fidx, fn in enumerate(FINGERS):
        for seg in (1, 2, 3):
            bname = f'{fn}_{seg:02d}.{side}'
            pb = rig.pose.bones.get(bname)
            if pb is None:
                continue
            if fn == 'thumb':
                # thumb curls around the lateral (X) axis and opposes the palm
                axis_world = (-s, 0.0, 0.0)
                amount = (0.55 + 0.35 * curl) * (1.35 if seg == 1 else (1.0 if seg == 2 else 0.8))
                angle = (curl * 0.95 + individual.get('thumb', 0.0)) * amount * 0.75
            else:
                axis_world = (0.0, s, 0.0)
                per_joint = (0.85, 1.05, 0.95)[seg - 1]
                angle = (curl * 1.20 * per_joint + individual.get(fn, 0.0))
            q_curl = _world_axis_quat(rig, bname, axis_world, angle)
            q = q_curl
            if seg == 1 and fn != 'thumb':
                offset = {'index': 1.0, 'middle': 0.3, 'ring': -0.3, 'pinky': -1.0}[fn]
                q_spread = _world_axis_quat(rig, bname, (-s, 0.0, 0.0), s * offset * spread * 0.42)
                q = q_spread @ q_curl
            if absolute:
                pb.rotation_quaternion = q
            else:
                pb.rotation_quaternion = pb.rotation_quaternion @ q
    rig.update_tag()
    _update()


# ---------------------------------------------------------------------------
# Twist / volume correction, look-at
# ---------------------------------------------------------------------------
def apply_twist_correction(rig, amount=1.0, sides=('L', 'R')):
    """Blend arm twist into the twist helper bones (volume preservation).

    The helper bones `upperarm_twist.*` / `forearm_twist.*` follow their parent
    bone partially, smoothing the candy-wrapper collapse of the shoulder and
    forearm in large twists.  amount 0..1 controls how much twist is shared.
    """
    rig = rig or get_rig()
    amount = max(0.0, min(1.0, float(amount)))
    for side in sides:
        for parent, twist, frac in (('upperarm', 'upperarm_twist', 0.45),
                                    ('lowerarm', 'forearm_twist', 0.35)):
            p_pb = rig.pose.bones[f'{parent}.{side}']
            t_pb = rig.pose.bones.get(f'{twist}.{side}')
            if t_pb is None:
                continue
            q_parent = p_pb.rotation_quaternion.copy()
            q_id = Quaternion((1.0, 0.0, 0.0, 0.0))
            t_pb.rotation_quaternion = q_id.slerp(q_parent, amount * frac)
    _set_prop(rig, 'twist_correction', amount)
    _update()


def set_look_at(rig, target=(0.0, -2.0, 1.55), eye_weight=1.0, head_weight=0.0):
    """Move the look-at target and (optionally) turn neck/head toward it.

    `lookat_target` drives both eye Damped Track constraints through the
    `eye_lookat` property.  `head_weight` adds an additive head/neck aim on
    top of the current keyed pose (0 = leave animation untouched).
    """
    rig = rig or get_rig()
    tgt = Vector(target)
    tb = rig.pose.bones['lookat_target']
    m = tb.matrix.copy()
    m.translation = tgt
    tb.matrix = m
    _set_prop(rig, 'eye_lookat', max(0.0, min(1.0, float(eye_weight))))
    if head_weight > 0.0:
        head = rig.pose.bones['head']
        neck = rig.pose.bones['neck']
        origin = (head.head + head.tail) * 0.5
        # Character faces -Y in rest; use the rest forward rotated by current pose
        cur_rot = head.matrix.to_quaternion()
        rest_rot = rig.data.bones['head'].matrix_local.to_quaternion()
        fwd_now = cur_rot @ (rest_rot.inverted() @ Vector((0.0, -1.0, 0.0)))
        desired = (tgt - origin)
        if desired.length > 1e-5 and fwd_now.length > 1e-5:
            desired.normalize()
            q_delta = fwd_now.rotation_difference(desired)
            q_part = Quaternion((1.0, 0.0, 0.0, 0.0)).slerp(q_delta, max(0.0, min(1.0, head_weight)))
            # convert world-space delta into each bone's local rest frame
            for pb, fac in ((neck, 0.35), (head, 0.65)):
                rr = bpy.data.objects[rig.name].data.bones[pb.name].matrix_local.to_quaternion()
                qw = Quaternion((1.0, 0.0, 0.0, 0.0)).slerp(q_part, fac)
                ql = rr.inverted() @ qw @ rr
                pb.rotation_quaternion = pb.rotation_quaternion @ ql
    rig.update_tag()
    _update()


# ---------------------------------------------------------------------------
# Secondary motion: deterministic hair spring simulation + bake
# ---------------------------------------------------------------------------
def bake_secondary(rig=None, strength=None, create_copy=False, copy_name=None, action=None):
    """Simulate a damped spring on the ponytail chain and key the result.

    The simulation is deterministic (fixed 1/30 s step, head motion sampled
    from the active action) and clamped, so it settles and cannot run away.
    With create_copy=True the result is written to a new action named
    `<action>_secondary`; otherwise the keys are written into the action.
    Returns the target action and per-bone key counts.
    """
    rig = rig or get_rig()
    scene = bpy.context.scene
    if action is None:
        action = rig.animation_data.action if rig.animation_data else None
    if action is None:
        raise RuntimeError('No active action to bake secondary motion into')
    if strength is None:
        strength = float(rig.get('secondary_strength', 1.0))
    f0, f1 = int(round(action.frame_range[0])), int(round(action.frame_range[1]))
    dt = 1.0 / max(1, scene.render.fps)

    # assign source action
    if rig.animation_data is None:
        rig.animation_data_create()
    rig.animation_data.action = action
    try:
        if action.slots:
            rig.animation_data.action_slot = action.slots[0]
    except Exception:
        pass

    hair_names = ['hair_01', 'hair_02', 'hair_03']
    # 1) sample base hair rotations and head motion per frame
    base = {n: {} for n in hair_names}
    samples = []
    prev_q = None
    prev_pos = None
    for f in range(f0, f1 + 1):
        scene.frame_set(f)
        _update()
        head = rig.pose.bones['head']
        q = head.matrix.to_quaternion()
        pos = head.head.copy()
        if prev_q is None:
            omega = Vector((0.0, 0.0, 0.0))
            lin = Vector((0.0, 0.0, 0.0))
        else:
            dq = q @ prev_q.inverted()
            if dq.w < 0.0:
                dq.negate()
            ang = dq.axis * dq.angle if dq.axis.length > 1e-6 else Vector((0.0, 0.0, 0.0))
            omega = ang / dt
            lin = (pos - prev_pos) / dt
        samples.append((q, pos, omega, lin))
        for n in hair_names:
            base[n][f] = rig.pose.bones[n].rotation_quaternion.copy()
        prev_q, prev_pos = q, pos

    # 2) integrate a damped spring driven by head angular velocity and motion
    rest_local = {}
    hair_quats = {n: {} for n in hair_names}
    chains = [('hair_01', 30.0, 6.0, 0.8), ('hair_02', 24.0, 5.0, 0.65), ('hair_03', 18.0, 4.0, 0.5)]
    states = {n: {'pitch': 0.0, 'yaw': 0.0, 'vp': 0.0, 'vy': 0.0} for n, _, _, _ in chains}
    prev_omega = Vector((0.0, 0.0, 0.0))
    for i, f in enumerate(range(f0, f1 + 1)):
        q, pos, omega, lin = samples[i]
        # head local axes in world space
        head_pb = rig.pose.bones['head']
        R = head_pb.matrix.to_quaternion() @ rig.data.bones['head'].matrix_local.to_quaternion().inverted()
        lat = R @ Vector((1.0, 0.0, 0.0))   # pitch axis (left-right)
        up = R @ Vector((0.0, 0.0, 1.0))    # yaw axis (twist)
        fwd = R @ Vector((0.0, -1.0, 0.0))
        ang_lat = omega.dot(lat)
        ang_up = omega.dot(up)
        accel = (omega - prev_omega) / dt
        prev_omega = omega
        lin_swing = (lin - (samples[i - 1][3] if i > 0 else Vector((0, 0, 0)))).dot(fwd) / dt
        for n, stiff, damp, gain in chains:
            st = states[n]
            tgt_p = max(-0.5, min(0.5, -0.085 * ang_lat * gain - 0.01 * lin_swing * gain))
            tgt_y = max(-0.5, min(0.5, -0.045 * ang_up * gain))
            st['vp'] += ((tgt_p - st['pitch']) * stiff - st['vp'] * damp) * dt
            st['pitch'] += st['vp'] * dt
            st['vy'] += ((tgt_y - st['yaw']) * stiff - st['vy'] * damp) * dt
            st['yaw'] += st['vy'] * dt
            st['pitch'] = max(-0.45, min(0.45, st['pitch']))
            st['yaw'] = max(-0.45, min(0.45, st['yaw']))
            s = float(strength)
            # local rest axes of the hair bone
            pb = rig.pose.bones[n]
            rr = rig.data.bones[n].matrix_local.to_quaternion()
            ax_p = rr.inverted() @ lat
            ax_y = rr.inverted() @ up
            q_off = Quaternion(ax_y.normalized(), st['yaw'] * s) @ Quaternion(ax_p.normalized(), st['pitch'] * s)
            hair_quats[n][f] = base[n][f] @ q_off

    # 3) write keys to the chosen action
    target = action
    if create_copy:
        target = action.copy()
        target.name = copy_name or (action.name + '_secondary')
        target.use_fake_user = True
    rig.animation_data.action = target
    try:
        if target.slots:
            rig.animation_data.action_slot = target.slots[0]
    except Exception:
        pass
    counts = {n: 0 for n in hair_names}
    for f in range(f0, f1 + 1):
        scene.frame_set(f)
        for n in hair_names:
            pb = rig.pose.bones[n]
            pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = hair_quats[n][f]
            pb.keyframe_insert('rotation_quaternion', frame=f, group=n)
            counts[n] += 1
    return target, counts


# ---------------------------------------------------------------------------
# Rebake a posed/constrained action to plain FK keys on the deform skeleton
# ---------------------------------------------------------------------------
def _topo_deform_bones(rig):
    order = []
    def walk(b):
        if b.use_deform:
            order.append(b.name)
        for c in b.children:
            walk(c)
    for b in rig.data.bones:
        if b.parent is None:
            walk(b)
    return order


def _basis_from_captured(rig, bone_name, pose_mats):
    bone = rig.data.bones[bone_name]
    if bone.parent is not None and bone.parent.name in pose_mats:
        rel_rest = bone.parent.matrix_local.inverted() @ bone.matrix_local
        base = pose_mats[bone.parent.name] @ rel_rest
    else:
        base = bone.matrix_local
    return base.inverted() @ pose_mats[bone_name]


def bake_visual_action(rig=None, source_action=None, new_name=None, frame_step=1):
    """Bake the current visual result (with IK/constraints) into a new action.

    Samples the evaluated pose of every deform bone on every frame of the
    source action and writes clean FK loc/rot/scale curves into a new action
    named `<source>_baked` (or `new_name`).  Use this after editing a pose
    with the IK controls / finger operators, then re-export with
    tools/export_and_bake.py (which uses whatever action names are in
    docs/animation_manifest.json / the export script lists).
    """
    rig = rig or get_rig()
    scene = bpy.context.scene
    if source_action is None:
        source_action = rig.animation_data.action if rig.animation_data else None
    if source_action is None:
        raise RuntimeError('No source action to bake')
    if rig.animation_data is None:
        rig.animation_data_create()
    rig.animation_data.action = source_action
    try:
        if source_action.slots:
            rig.animation_data.action_slot = source_action.slots[0]
    except Exception:
        pass
    f0, f1 = int(round(source_action.frame_range[0])), int(round(source_action.frame_range[1]))
    deform = _topo_deform_bones(rig)
    captured = {}
    for f in range(f0, f1 + 1, max(1, frame_step)):
        scene.frame_set(f)
        _update()
        captured[f] = {n: rig.pose.bones[n].matrix.copy() for n in deform}
    baked = bpy.data.actions.new(new_name or (source_action.name + '_baked'))
    baked.use_fake_user = True
    rig.animation_data.action = baked
    try:
        slot = baked.slots.new(id_type='OBJECT', name=rig.name)
        rig.animation_data.action_slot = slot
    except Exception:
        pass
    for f in sorted(captured):
        scene.frame_set(f)
        mats = captured[f]
        for n in deform:
            pb = rig.pose.bones[n]
            basis = _basis_from_captured(rig, n, mats)
            loc, rot, scl = basis.decompose()
            pb.location = loc
            pb.rotation_mode = 'QUATERNION'
            pb.rotation_quaternion = rot
            pb.scale = scl
            pb.keyframe_insert('location', frame=f, group=n)
            pb.keyframe_insert('rotation_quaternion', frame=f, group=n)
            pb.keyframe_insert('scale', frame=f, group=n)
    baked['baked_from'] = source_action.name
    baked['baked_frames'] = f1 - f0 + 1
    return baked


def save_rig_defaults(rig=None):
    """Install missing props/UI metadata and store default control values."""
    rig = rig or get_rig()
    ensure_props(rig)
    return rig


# ---------------------------------------------------------------------------
# UI (registered when this text block is executed)
# ---------------------------------------------------------------------------
_bl_rna_classes = []

try:
    from bpy.props import EnumProperty, StringProperty, FloatProperty, BoolProperty
    from bpy.types import Operator, Panel, PropertyGroup

    class MORPHRIG_OT_action(Operator):
        bl_idname = 'morphrig.action'
        bl_label = 'MORPHRIG Rig Action'
        bl_description = 'Operate the MORPHRIG authoring rig'
        bl_options = {'REGISTER', 'UNDO'}

        action: EnumProperty(items=[
            ('RESET', 'Reset Pose', 'Reset rest pose and clear active action'),
            ('ARM_FK_IK', 'Arm FK>IK', 'Match and enable IK arm'),
            ('ARM_IK_FK', 'Arm IK>FK', 'Match and return arm to FK'),
            ('LEG_FK_IK', 'Leg FK>IK', 'Match and enable IK leg'),
            ('LEG_IK_FK', 'Leg IK>FK', 'Match and return leg to FK'),
            ('FOOT_ROLL', 'Foot Roll', 'Roll planted foot on ball/heel pivot'),
            ('FINGERS', 'Apply Fingers', 'Apply finger curl/spread sliders'),
            ('TWIST', 'Apply Twist Correction', 'Share arm twist into twist bones'),
            ('LOOKAT', 'Set Look-At Here', 'Aim eyes at lookat_target; optional head aim'),
            ('BAKE_SECONDARY', 'Bake Secondary', 'Bake hair spring lag into a copy of active action'),
            ('BAKE_ACTION', 'Bake FK Action Copy', 'Bake constrained pose to new FK action'),
            ('SAVE_TEXT', 'Save rig_controls.py into .blend', 'Store this script text block'),
        ], default='RESET')
        side: EnumProperty(items=[('L', 'Left', ''), ('R', 'Right', ''), ('B', 'Both', '')], default='B')
        angle: FloatProperty(name='Foot Roll Angle', default=15.0, min=-45.0, max=45.0)
        head_weight: FloatProperty(name='Head Aim', default=0.0, min=0.0, max=1.0)
        copy_name: StringProperty(name='Bake Action Name', default='')

        def execute(self, context):
            rig = get_rig(context)
            ensure_props(rig)
            if self.action == 'RESET':
                reset_pose(rig, clear_action=True)
            elif self.action == 'ARM_FK_IK':
                arm_fk_to_ik(rig, 'L' if self.side != 'R' else 'R')
            elif self.action == 'ARM_IK_FK':
                arm_ik_to_fk(rig, 'L' if self.side != 'R' else 'R')
            elif self.action == 'LEG_FK_IK':
                leg_fk_to_ik(rig, 'L' if self.side != 'R' else 'R')
            elif self.action == 'LEG_IK_FK':
                leg_ik_to_fk(rig, 'L' if self.side != 'R' else 'R')
            elif self.action == 'FOOT_ROLL':
                foot_roll(rig, 'L' if self.side != 'R' else 'R', self.angle)
            elif self.action == 'FINGERS':
                sides = ('L', 'R') if self.side == 'B' else (self.side,)
                for s in sides:
                    apply_fingers(rig, s, float(rig[f'finger_curl_{s}']), float(rig[f'finger_spread_{s}']))
            elif self.action == 'TWIST':
                apply_twist_correction(rig, float(rig.get('twist_correction', 1.0)))
            elif self.action == 'LOOKAT':
                tb = rig.pose.bones['lookat_target']
                # target is wherever the lookat_target bone currently sits
                set_look_at(rig, tb.head.copy(), float(rig.get('eye_lookat', 1.0)), self.head_weight)
            elif self.action == 'BAKE_SECONDARY':
                try:
                    act, counts = bake_secondary(rig, create_copy=True, copy_name=self.copy_name or None)
                    self.report({'INFO'}, f'Secondary baked -> {act.name}')
                except Exception as e:
                    self.report({'ERROR'}, str(e))
                    return {'CANCELLED'}
            elif self.action == 'BAKE_ACTION':
                try:
                    baked = bake_visual_action(rig, new_name=self.copy_name or None)
                    self.report({'INFO'}, f'Baked -> {baked.name}')
                except Exception as e:
                    self.report({'ERROR'}, str(e))
                    return {'CANCELLED'}
            elif self.action == 'SAVE_TEXT':
                txt = bpy.data.texts.get('rig_controls.py') or bpy.data.texts.new('rig_controls.py')
                if '__file__' in globals():
                    try:
                        txt.clear()
                        with open(__file__, 'r') as fh:
                            txt.write(fh.read())
                    except Exception:
                        pass
            return {'FINISHED'}

    class MORPHRIG_PT_rig(Panel):
        bl_label = 'MORPHRIG Rig Controls'
        bl_idname = 'MORPHRIG_PT_rig'
        bl_space_type = 'VIEW_3D'
        bl_region_type = 'UI'
        bl_category = 'MORPHRIG'

        def draw(self, context):
            layout = self.layout
            rig = get_rig(context)
            col = layout.column(align=True)
            col.label(text='Pose & Reset (action is kept in file)')
            col.operator('morphrig.action', text='Reset Rest Pose / Clear Action').action = 'RESET'
            col.separator()
            col.label(text='IK / FK (pose-matched operators)')
            for s in ('L', 'R'):
                layout.prop(rig, f'["ik_arm_{s}"]', text=f'Arm {s} IK Influence', slider=True)
            row = layout.row(align=True)
            for s in ('L', 'R'):
                o = row.operator('morphrig.action', text=f'Arm {s} FK>IK'); o.action = 'ARM_FK_IK'; o.side = s
            row = layout.row(align=True)
            for s in ('L', 'R'):
                o = row.operator('morphrig.action', text=f'Arm {s} IK>FK'); o.action = 'ARM_IK_FK'; o.side = s
            row = layout.row(align=True)
            for s in ('L', 'R'):
                o = row.operator('morphrig.action', text=f'Leg {s} FK>IK'); o.action = 'LEG_FK_IK'; o.side = s
            row = layout.row(align=True)
            for s in ('L', 'R'):
                o = row.operator('morphrig.action', text=f'Leg {s} IK>FK'); o.action = 'LEG_IK_FK'; o.side = s
            for s in ('L', 'R'):
                layout.prop(rig, f'["ik_leg_{s}"]', text=f'Leg {s} IK Influence', slider=True)
            col.separator()
            col.label(text='Foot roll (IK foot, planted pivot)')
            for s in ('L', 'R'):
                row = layout.row(align=True)
                o1 = row.operator('morphrig.action', text=f'{s} Heel Lift +15'); o1.action = 'FOOT_ROLL'; o1.side = s; o1.angle = 15.0
                o2 = row.operator('morphrig.action', text=f'{s} Toes Up -15'); o2.action = 'FOOT_ROLL'; o2.side = s; o2.angle = -15.0
            col.separator()
            col.label(text='Fingers (curl / spread sliders)')
            for s in ('L', 'R'):
                row = layout.row(align=True)
                row.prop(rig, f'["finger_curl_{s}"]', text=f'Curl {s}', slider=True)
                row.prop(rig, f'["finger_spread_{s}"]', text=f'Spread {s}', slider=True)
            row = layout.row(align=True)
            o = row.operator('morphrig.action', text='Apply L'); o.action = 'FINGERS'; o.side = 'L'
            o = row.operator('morphrig.action', text='Apply R'); o.action = 'FINGERS'; o.side = 'R'
            o = row.operator('morphrig.action', text='Apply Both'); o.action = 'FINGERS'; o.side = 'B'
            col.separator()
            col.label(text='Torso / Twist / Look-at')
            layout.prop(rig, '["twist_correction"]', text='Twist Correction', slider=True)
            layout.operator('morphrig.action', text='Apply Twist Correction').action = 'TWIST'
            layout.prop(rig, '["eye_lookat"]', text='Eye Look-At Weight', slider=True)
            layout.prop(rig, '["lookat_weight"]', text='Head Look-At Weight', slider=True)
            o = layout.operator('morphrig.action', text='Aim At lookat_target Bone'); o.action = 'LOOKAT'
            o.head_weight = float(rig.get('lookat_weight', 0.0))
            col.separator()
            col.label(text='Global Scale / Secondary')
            layout.prop(rig, '["global_scale"]', text='Global Scale', slider=True)
            layout.prop(rig, '["secondary_strength"]', text='Hair Secondary Strength', slider=True)
            layout.operator('morphrig.action', text='Bake Hair Secondary (copy of action)').action = 'BAKE_SECONDARY'
            layout.operator('morphrig.action', text='Bake Constrained Pose to FK Action').action = 'BAKE_ACTION'
            col.separator()
            layout.label(text='Files: source/generators/rig_controls.py')

    _bl_rna_classes = [MORPHRIG_OT_action, MORPHRIG_PT_rig]

    def register():
        for cls in _bl_rna_classes:
            try:
                bpy.utils.unregister_class(cls)
            except Exception:
                pass
            bpy.utils.register_class(cls)
        try:
            ensure_props(get_rig())
        except Exception:
            pass

    def unregister():
        for cls in reversed(_bl_rna_classes):
            try:
                bpy.utils.unregister_class(cls)
            except Exception:
                pass

    if __name__ != '__main__' or True:
        try:
            register()
        except Exception as e:
            print('[rig_controls] register failed:', e)
except Exception as _ui_err:  # allows use of the helper functions in background mode
    print('[rig_controls] UI unavailable:', _ui_err)


if __name__ == '__main__':
    try:
        save_rig_defaults()
        print('[rig_controls] MORPHRIG rig controls installed. Open N-panel > MORPHRIG tab.')
    except Exception as e:
        print('[rig_controls] setup note:', e)
