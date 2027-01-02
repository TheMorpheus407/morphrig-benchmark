#!/usr/bin/env python3
"""Builds the complete 96-entry animation inventory for the MORPHRIG Operative.
Run: blender -b --factory-startup -P build_animations.py -- <Operative.blend> <MorphRig_root>
All motion is authored procedurally here (no downloaded motion data).
"""
import bpy, math, os, sys, json, csv, time
from mathutils import Vector, Matrix, Euler, Quaternion
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from anim_lib import *

RAD = math.radians

# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def face_merge(state, *dicts):
    f = dict(state.get('face', {}))
    for d in dicts:
        if not d:
            continue
        for k, v in d.items():
            f[k] = max(0.0, min(1.0, float(v)))
    state['face'] = f
    return state


def with_face(state, preset=None, **vals):
    f = dict(state.get('face', {}))
    if preset:
        for k, v in facial_preset(preset).items():
            f[k] = max(f.get(k, 0.0), v)
    for k, v in vals.items():
        if v is not None:
            f[k] = v
    state['face'] = f
    return state


def blink_val(t, times, dur=0.14):
    v = 0.0
    for bt in times:
        x = abs(t - bt) / (dur * 0.5)
        if x < 1.0:
            v = max(v, 1.0 - x * x * (3 - 2 * x))
    return v


def add_blinks(states_frames, times, left=True, right=True, dur=0.14):
    for fr, st in states_frames:
        t = (fr - 1) / FPS
        b = blink_val(t, times, dur)
        if b > 0.001:
            f = dict(st.get('face', {}))
            if left:
                f['blink_L'] = max(f.get('blink_L', 0.0), b)
            if right:
                f['blink_R'] = max(f.get('blink_R', 0.0), b)
            st['face'] = f
    return states_frames


def sample_proc(dur, fn, loop=False):
    intervals = int(round(dur * 30))
    N = intervals + 1
    out = []
    for i in range(N):
        t = i / FPS
        u = (i / intervals) if intervals > 0 else 0.0
        st = fn(t, u)
        out.append((i + 1, st))
    return out


def keyclip(dur, keyposes, ease=True):
    intervals = max(1, int(round(dur * 30)))
    frames = intervals + 1
    kp = []
    for t, st in keyposes:
        fr = 1.0 + max(0.0, min(1.0, t / dur)) * intervals
        kp.append((fr, st))
    fn = keypose_fn(kp, frames, ease=ease)
    return [(i + 1, fn(float(i + 1))) for i in range(frames)]


def add_root_motion(states_frames, dx, dy, dist=2.0, dz=0.0):
    """Linearly drive the root bone by dist along (dx,dy) in root-motion clips."""
    total = len(states_frames) - 1
    for fr, st in states_frames:
        u = (fr - 1) / total
        st['root_x'] = dx * dist * u
        st['root_y'] = dy * dist * u
        st['root_z'] = dz * u
    return states_frames


def blend_pose(a, b, t):
    return blend_states(a, b, t)


DIRS = {
    'f': (0.0, -1.0), 'fl': (0.70710678, -0.70710678), 'l': (1.0, 0.0), 'bl': (0.70710678, 0.70710678),
    'b': (0.0, 1.0), 'br': (-0.70710678, 0.70710678), 'r': (-1.0, 0.0), 'fr': (-0.70710678, -0.70710678),
}


def foot_pose_from_gait(d, T, ph, side, s, kind):
    dx, dy = d
    if kind == 'walk':
        A = 0.28 if abs(dy) > 0.85 else (0.22 if abs(dx) < 0.4 or abs(dy) < 0.4 else 0.20)
        if abs(dx) > 0.85:
            A = 0.16
        base_x = 0.106 + (0.085 if abs(dx) > 0.85 else (0.045 if abs(dx) > 0.35 else 0.0))
        sf = 0.62
        lift = 0.105
        toe_off_pitch = 18.0
        contact_pitch = -9.0
    elif kind == 'run':
        A = 0.42 if abs(dy) > 0.85 else 0.29
        if abs(dx) > 0.85:
            A = 0.24
        base_x = 0.106 + (0.085 if abs(dx) > 0.85 else (0.050 if abs(dx) > 0.35 else 0.0))
        sf = 0.38
        lift = 0.24
        toe_off_pitch = 28.0
        contact_pitch = -6.0
    else:  # sprint
        A = 0.50
        base_x = 0.106
        sf = 0.33
        lift = 0.30
        toe_off_pitch = 34.0
        contact_pitch = -4.0
    phase = (ph + (0.0 if side == 'L' else 0.5)) % 1.0
    if phase < sf:
        u = phase / sf
        disp = A * (1.0 - 2.0 * u)
        if kind == 'walk':
            pitch = toe_off_pitch * smooth((phase - 0.47) / (sf - 0.47)) if phase > 0.47 else 0.0
        else:
            pitch = toe_off_pitch * smooth((phase - 0.24) / (sf - 0.24)) if phase > 0.24 else 0.0
        z = foot_z_for_pitch(pitch)
        toe_pitch = -pitch
    else:
        u = (phase - sf) / (1.0 - sf)
        disp = A * (-1.0 + 2.0 * smooth(u))
        lift_curve = math.sin(math.pi * u)
        lift_add = lift * lift_curve
        pitch = toe_off_pitch * (1.0 - u) ** 1.5 - 12.0 * math.sin(math.pi * u) + contact_pitch * u * u
        z = 0.095 + lift_add + (foot_z_for_pitch(pitch) - 0.095)
        toe_pitch = -pitch * 0.35
    fx = s * base_x + dx * disp
    fy = 0.010 + dy * disp
    # heading-relative partial foot yaw
    heading = math.degrees(math.atan2(dx, -dy))
    if heading > 180: heading -= 360
    if heading < -180: heading += 360
    if abs(dx) > 0.85:
        yaw = heading * 0.28
    elif abs(dx) > 0.35:
        yaw = heading * 0.16
    else:
        yaw = 0.0
    yaw += s * 3.0
    return fx, fy, z, pitch, yaw, toe_pitch


def gait_state(t, T, kind, d):
    ph = (t / T) % 1.0
    c = math.cos(2 * math.pi * ph)
    sn = math.sin(2 * math.pi * ph)
    c2 = math.cos(4 * math.pi * ph)
    dx, dy = d
    if kind == 'walk':
        pelvis_z = -0.045 + 0.016 * c2
        lean = 5.0
        swing = 22.0 if abs(dx) < 0.4 else 10.0
        elbow_base = 22.0
        elbow_var = 12.0
        arm_out = 7.0 + 5.0 * abs(dx)
        grip = 0.15
        pelvis_yaw_amp = 4.0
        head_stab = 0.85
        yaw_bob = 0.012
    elif kind == 'run':
        pelvis_z = -0.075 + 0.036 * c2
        lean = 13.0
        swing = 52.0 if abs(dx) < 0.4 else 26.0
        elbow_base = 72.0
        elbow_var = 20.0
        arm_out = 11.0
        grip = 0.55
        pelvis_yaw_amp = 8.0
        head_stab = 0.75
        yaw_bob = 0.018
    else:
        pelvis_z = -0.095 + 0.028 * c2
        lean = 21.0
        swing = 74.0
        elbow_base = 88.0
        elbow_var = 18.0
        arm_out = 12.0
        grip = 0.72
        pelvis_yaw_amp = 11.0
        head_stab = 0.6
        yaw_bob = 0.016
    st = make_state()
    st['pelvis_z'] = pelvis_z
    st['pelvis_x'] = 0.014 * sn * (1.0 - 0.4 * abs(dx))
    st['pelvis_y'] = 0.004 * c2
    st['pelvis_yaw'] = pelvis_yaw_amp * sn * (1.0 if abs(dy) > 0.4 else 0.4)
    st['pelvis_roll'] = 2.0 * sn * (1.0 if abs(dy) > 0.4 else 0.2)
    st['pelvis_pitch'] = 1.5
    lf = lean * (-dy)
    lr = lean * dx
    st['spine1_pitch'] = lf * 0.34
    st['spine1_roll'] = lr * 0.34
    st['spine2_pitch'] = lf * 0.32
    st['spine2_roll'] = lr * 0.32
    st['spine3_pitch'] = lf * 0.18
    st['spine3_roll'] = lr * 0.18
    st['spine1_yaw'] = -pelvis_yaw_amp * sn * 0.35
    st['spine2_yaw'] = -pelvis_yaw_amp * sn * 0.45
    st['spine3_yaw'] = -pelvis_yaw_amp * sn * 0.35
    st['neck_pitch'] = -lf * 0.25 + 2.0 * c2
    st['head_pitch'] = -lf * 0.2
    st['head_yaw'] = -st['spine3_yaw'] * 0.7 - st['pelvis_yaw'] * 0.3
    st['head_roll'] = -lr * 0.25
    # arms (opposite legs)
    arm_swing = swing * c
    if abs(dx) > 0.85:
        arm_swing *= 0.55
    st['arm_L_mode'] = 0.0; st['arm_R_mode'] = 0.0
    st['arm_L_fwd'] = -arm_swing
    st['arm_R_fwd'] = arm_swing
    st['arm_L_out'] = arm_out
    st['arm_R_out'] = arm_out
    st['elbow_L_bend'] = elbow_base + elbow_var * max(0.0, -c) + elbow_var * 0.3
    st['elbow_R_bend'] = elbow_base + elbow_var * max(0.0, c) + elbow_var * 0.3
    st['clav_L_up'] = 2.0; st['clav_R_up'] = 2.0
    st['grip_L'] = grip; st['grip_R'] = grip
    # legs IK
    for side, s in (('L', 1.0), ('R', -1.0)):
        fx, fy, fz, fp, fyaw, tp = foot_pose_from_gait(d, T, ph, side, s, kind)
        st[f'foot_{side}_x'] = fx; st[f'foot_{side}_y'] = fy; st[f'foot_{side}_z'] = fz
        st[f'foot_{side}_pitch'] = fp; st[f'foot_{side}_yaw'] = fyaw
        st[f'toe_{side}_pitch'] = tp
        # leg pole follows travel slightly for strafes
        st[f'knee_{side}_x'] = s * 0.12 + dx * 0.10
        st[f'knee_{side}_y'] = -0.85 + (-dy) * 0.08
        st[f'toe_{side}_pitch'] = tp
    # hair sway
    st['hair1_pitch'] = -6.0 * c2 - 3.0 * lean * 0.2
    st['hair1_roll'] = 4.0 * sn
    st['hair2_pitch'] = -5.0 * math.sin(2 * math.pi * ph - 0.5)
    st['hair3_pitch'] = -4.0 * math.sin(2 * math.pi * ph - 1.0)
    st['head_yaw'] = st.get('head_yaw', 0.0)
    st['eye_yaw'] = -dx * 8.0
    with_face(st, 'focus' if kind != 'walk' else None)
    if kind == 'walk':
        face_merge(st, {'squint_L': 0.1, 'squint_R': 0.1})
    return st


# ----------------------------------------------------------------------------
# clip definitions
# ----------------------------------------------------------------------------
CLIP_BUILDERS = {}
CLIP_META = {}

def register(cid, dur, form, root_policy, layer, entry, exit_state, desc=None, markers=None,
             speed=None, root_vec=None, builder=None):
    CLIP_BUILDERS[cid] = builder
    CLIP_META[cid] = dict(id=cid, duration_requested=dur, form=form, root_motion=root_policy,
                          layer=layer, entry=entry, exit_state=exit_state, speed_cm_s=speed,
                          markers=markers or [], root_motion_vector_m=root_vec or [0.0, 0.0, 0.0],
                          description=desc or '')

def build_idle_relaxed():
    dur = 3.0; T = dur
    def fn(t, u):
        w = 2 * math.pi * t / T
        b = math.sin(w * 2)  # breathing 2 cycles in 3s
        st = make_state()
        st['pelvis_x'] = 0.018 * math.sin(w)
        st['pelvis_y'] = 0.004 * math.cos(w)
        st['pelvis_z'] = -0.004 + 0.006 * b
        st['pelvis_roll'] = 1.6 * math.sin(w)
        st['pelvis_yaw'] = 2.2 * math.sin(w)
        st['spine1_pitch'] = 1.4 * b + 0.5
        st['spine1_roll'] = -0.8 * math.sin(w)
        st['spine2_pitch'] = 1.8 * b
        st['spine2_yaw'] = -1.6 * math.sin(w)
        st['spine3_pitch'] = 1.2 * b
        st['neck_pitch'] = -0.8 * b
        st['head_yaw'] = 7.0 * math.sin(w + 0.6)
        st['head_pitch'] = 2.0 + 1.2 * math.sin(w * 2 + 0.4)
        st['head_roll'] = 2.0 * math.sin(w + 0.9)
        st['eye_yaw'] = 6.0 * math.sin(w + 0.4)
        st['eye_pitch'] = 1.5 * math.sin(w * 1.0)
        st['arm_L_mode'] = 0.0; st['arm_R_mode'] = 0.0
        st['arm_L_fwd'] = 2.0 * b; st['arm_R_fwd'] = -1.5 * b
        st['arm_L_out'] = 4.0 + 1.5 * b; st['arm_R_out'] = 4.0 + 1.5 * b
        st['elbow_L_bend'] = 10.0 + 2.5 * b; st['elbow_R_bend'] = 11.0 + 2.5 * b
        st['arm_L_twist'] = -4.0; st['arm_R_twist'] = 4.0
        st['grip_L'] = 0.18 + 0.04 * b; st['grip_R'] = 0.20 + 0.04 * b
        st['foot_L_x'] = 0.115; st['foot_L_y'] = -0.01
        st['foot_R_x'] = -0.115; st['foot_R_y'] = 0.02
        st['foot_L_yaw'] = 4.0; st['foot_R_yaw'] = -5.0
        st['hair1_pitch'] = -3.0 + 2.0 * b
        st['hair1_roll'] = 2.5 * math.sin(w + 0.5)
        st['hair2_pitch'] = -3.0 * math.sin(w * 2 - 0.4)
        st['hair3_pitch'] = -2.5 * math.sin(w * 2 - 0.8)
        with_face(st, 'neutral')
        return st
    frames = sample_proc(dur, fn)
    add_blinks(frames, [1.15, 2.35])
    # ensure loop closure
    frames[-1] = (frames[-1][0], frames[0][1])
    return frames, [{'name': 'breath_in', 'frame': 1}, {'name': 'weight_shift', 'frame': 23, 'time': round(22/30, 3)}], 'relaxed_stand', 'relaxed_stand'
register('idle_relaxed', 3.0, 'loop', 'in_place', 'base', 'relaxed_stand', 'relaxed_stand', builder=build_idle_relaxed)


def build_idle_combat():
    dur = 2.4; T = dur
    def fn(t, u):
        w = 2 * math.pi * t / T
        b = math.sin(w * 2)
        sway = math.sin(w)
        st = make_state()
        st['pelvis_z'] = -0.075 + 0.010 * b
        st['pelvis_x'] = 0.010 * sway
        st['pelvis_y'] = -0.010 + 0.006 * math.cos(w)
        st['pelvis_yaw'] = 14.0 + 2.5 * sway
        st['pelvis_pitch'] = 4.0
        st['spine1_pitch'] = 6.0 + 1.0 * b
        st['spine1_yaw'] = -6.0 - 1.0 * sway
        st['spine2_pitch'] = 4.0 + 1.0 * b
        st['spine2_yaw'] = -5.0 - 1.0 * sway
        st['spine3_yaw'] = -3.0
        st['neck_yaw'] = 2.0
        st['head_yaw'] = 5.0 + 2.0 * math.sin(w)
        st['head_pitch'] = -2.0 + 0.8 * b
        st['head_roll'] = 1.5 * sway
        st['eye_yaw'] = 3.0 * math.sin(w)
        # left cyber arm guard: forward and bent
        st['arm_L_mode'] = 1.0
        st['hand_L_x'] = 0.23 + 0.012 * sway
        st['hand_L_y'] = -0.34 + 0.012 * b
        st['hand_L_z'] = 1.20 + 0.012 * b
        st['pole_L_x'] = 0.55; st['pole_L_y'] = 0.30; st['pole_L_z'] = -0.20
        st['wrist_L_pitch'] = -55.0
        st['grip_L'] = 0.55
        # right organic arm ready low guard
        st['arm_R_mode'] = 1.0
        st['hand_R_x'] = -0.30 + 0.012 * sway
        st['hand_R_y'] = -0.28 + 0.012 * b
        st['hand_R_z'] = 1.08 + 0.012 * b
        st['pole_R_x'] = -0.55; st['pole_R_y'] = 0.30; st['pole_R_z'] = -0.25
        st['wrist_R_pitch'] = -25.0
        st['grip_R'] = 0.42
        # staggered stance
        st['foot_L_x'] = 0.145; st['foot_L_y'] = -0.07; st['foot_L_yaw'] = 12.0
        st['foot_R_x'] = -0.155; st['foot_R_y'] = 0.09; st['foot_R_yaw'] = -16.0
        st['knee_L_x'] = 0.25; st['knee_R_x'] = -0.25
        st['hair1_pitch'] = -4.0 + 1.5 * b
        st['hair1_roll'] = 2.0 * sway
        st['hair2_pitch'] = -2.5 * math.sin(w * 2 - 0.5)
        with_face(st, 'focus')
        return st
    frames = sample_proc(dur, fn)
    add_blinks(frames, [1.3])
    frames[-1] = (frames[-1][0], frames[0][1])
    return frames, [{'name': 'ready_breath', 'frame': 1}], 'combat_ready', 'combat_ready'
register('idle_combat', 2.4, 'loop', 'in_place', 'base', 'combat_ready', 'combat_ready', builder=build_idle_combat)


def build_idle_wounded():
    dur = 3.2; T = dur
    def fn(t, u):
        w = 2 * math.pi * t / T
        b = math.sin(w * 2)
        sway = math.sin(w)
        st = make_state()
        st['pelvis_z'] = -0.16 + 0.012 * b
        st['pelvis_x'] = 0.026 + 0.010 * sway
        st['pelvis_y'] = 0.02
        st['pelvis_pitch'] = 13.0 + 1.2 * b
        st['pelvis_roll'] = 6.0 + 2.0 * sway
        st['pelvis_yaw'] = -8.0
        st['spine1_pitch'] = 12.0 + 1.8 * b
        st['spine1_roll'] = 7.0 + 1.5 * sway
        st['spine1_yaw'] = 5.0
        st['spine2_pitch'] = 11.0 + 1.5 * b
        st['spine2_roll'] = 5.0
        st['spine3_pitch'] = 7.0
        st['spine3_yaw'] = 4.0
        st['neck_pitch'] = 5.0
        st['head_pitch'] = 4.0 + 1.0 * b
        st['head_roll'] = -5.0 + 2.0 * sway
        st['head_yaw'] = -5.0
        st['eye_pitch'] = -3.0
        # right hand clutches left rib/flank
        st['arm_R_mode'] = 1.0
        st['hand_R_x'] = -0.07 + 0.008 * sway
        st['hand_R_y'] = -0.20
        st['hand_R_z'] = 1.16 + 0.008 * b
        st['pole_R_x'] = -0.50; st['pole_R_y'] = 0.10; st['pole_R_z'] = -0.30
        st['wrist_R_pitch'] = -70.0; st['wrist_R_yaw'] = -25.0
        st['grip_R'] = 0.55
        # left arm hangs defensively
        st['arm_L_mode'] = 1.0
        st['hand_L_x'] = 0.34
        st['hand_L_y'] = -0.12 + 0.01 * b
        st['hand_L_z'] = 0.95 + 0.01 * b
        st['pole_L_x'] = 0.40; st['pole_L_y'] = 0.25; st['pole_L_z'] = -0.30
        st['wrist_L_pitch'] = -15.0
        st['grip_L'] = 0.35
        # uneven feet, favoring right leg
        st['foot_L_x'] = 0.125; st['foot_L_y'] = -0.10; st['foot_L_yaw'] = 14.0
        st['foot_R_x'] = -0.14; st['foot_R_y'] = 0.11; st['foot_R_yaw'] = -18.0
        st['knee_L_x'] = 0.28; st['knee_R_x'] = -0.22
        st['hair1_pitch'] = 6.0 + 3.0 * b
        st['hair1_roll'] = 3.0 * sway
        st['hair2_pitch'] = 4.0 * math.sin(w * 2 - 0.4)
        with_face(st, 'pain', squint_L=0.45, squint_R=0.35, brow_lower_L=0.5, brow_lower_R=0.5, mouth_frown_L=0.4, mouth_frown_R=0.4)
        return st
    frames = sample_proc(dur, fn)
    add_blinks(frames, [1.4, 2.7], right=False)
    frames[-1] = (frames[-1][0], frames[0][1])
    return frames, [{'name': 'wince', 'frame': 22}, {'name': 'labored_breath', 'frame': 48}], 'wounded_stand', 'wounded_stand'
register('idle_wounded', 3.2, 'loop', 'in_place', 'base', 'wounded_stand', 'wounded_stand', builder=build_idle_wounded)


def make_gait_builder(kind, direction_key):
    def builder():
        dur = {'walk': 0.8, 'run': 0.6666667, 'sprint': 0.5}[kind]
        T = round(dur * 30) / 30.0
        d = DIRS[direction_key]
        def fn(t, u):
            return gait_state(t, T, kind, d)
        frames = sample_proc(T, fn)
        frames[-1] = (frames[-1][0], frames[0][1])
        # markers
        if kind == 'walk': sf = 0.62
        elif kind == 'run': sf = 0.38
        else: sf = 0.33
        mk = [
            {'name': f'foot_L_contact', 'time': 0.0, 'frame': 1},
            {'name': f'foot_R_contact', 'time': round(T * 0.5, 3), 'frame': 1 + round(30 * T * 0.5)},
        ]
        return frames, mk, f'{kind}_{direction_key}', f'{kind}_{direction_key}'
    return builder


for k in ('walk', 'run'):
    for dk in ('f', 'fl', 'l', 'bl', 'b', 'br', 'r', 'fr'):
        cid = f'{k}_{dk}'
        register(cid, 0.8 if k == 'walk' else 0.6667, 'loop', 'in_place', 'base',
                 f'{k}_{dk}', f'{k}_{dk}', speed=150 if k == 'walk' else 400,
                 builder=make_gait_builder(k, dk))


def build_sprint_f():
    dur = 0.5; T = round(dur * 30) / 30.0
    frames = sample_proc(T, lambda t, u: gait_state(t, T, 'sprint', DIRS['f']))
    frames[-1] = (frames[-1][0], frames[0][1])
    mk = [{'name': 'foot_L_contact', 'time': 0.0, 'frame': 1},
          {'name': 'foot_R_contact', 'time': round(T * 0.5, 3), 'frame': 1 + round(T * 0.5 * 30)},
          {'name': 'foot_L_pushoff', 'time': round(T * 0.33, 3), 'frame': 1 + round(T * 0.33 * 30)}]
    return frames, mk, 'sprint_f', 'sprint_f'
register('sprint_f', 0.5, 'loop', 'in_place', 'base', 'sprint_f', 'sprint_f', speed=650, builder=build_sprint_f)


def build_start_f():
    s0 = make_state(pelvis_z=-0.02, pelvis_pitch=2, spine1_pitch=3, arm_L_fwd=3, arm_R_fwd=-3,
                    arm_L_out=4, arm_R_out=4, elbow_L_bend=12, elbow_R_bend=12, grip_L=0.2, grip_R=0.2,
                    foot_L_x=0.115, foot_R_x=-0.115)
    with_face(s0, 'focus')
    # anticipation crouch
    s1 = make_state(pelvis_z=-0.16, pelvis_pitch=14, pelvis_y=-0.03, spine1_pitch=16, spine2_pitch=12,
                    arm_L_fwd=-28, arm_R_fwd=25, arm_L_out=8, arm_R_out=8, elbow_L_bend=55, elbow_R_bend=60,
                    grip_L=0.5, grip_R=0.5, foot_L_x=0.13, foot_L_y=-0.08, foot_R_x=-0.13, foot_R_y=0.06,
                    foot_R_pitch=8, foot_R_z=0.115)
    with_face(s1, 'focus')
    # drive stride
    s2 = gait_state(0.02, 0.6667, 'run', DIRS['f'])
    s2['pelvis_z'] = -0.10; s2['spine1_pitch'] = 16; s2['spine2_pitch'] = 12
    s2['arm_L_fwd'] = 45; s2['arm_R_fwd'] = -35; s2['elbow_R_bend'] = 80; s2['elbow_L_bend'] = 70
    # enter run stride phase 0
    s3 = gait_state(0.0, 0.6667, 'run', DIRS['f'])
    s3['pelvis_z'] = -0.085
    with_face(s2, 'focus'); with_face(s3, 'focus')
    frames = keyclip(0.6, [(0.0, s0), (0.18, s1), (0.38, s2), (0.60, s3)])
    mk = [{'name': 'anticipation', 'time': 0.18, 'frame': 1 + round(0.18 * 30)},
          {'name': 'foot_contact', 'time': 0.38, 'frame': 1 + round(0.38 * 30)},
          {'name': 'accelerate', 'time': 0.50, 'frame': 1 + round(0.50 * 30)}]
    return frames, mk, 'stand', 'run_f'
register('start_f', 0.6, 'one_shot', 'in_place', 'base', 'stand', 'run_f', speed=150, builder=build_start_f)


def build_stop_f():
    # start in run stride, brake to planted forward stance
    s0 = gait_state(0.0, 0.6667, 'run', DIRS['f'])
    s1 = gait_state(0.16, 0.6667, 'run', DIRS['f'])
    s1['pelvis_z'] = -0.13; s1['spine1_pitch'] = 16; s1['spine2_pitch'] = 10
    with_face(s1, 'focus')
    s2 = make_state(pelvis_z=-0.13, pelvis_pitch=8, pelvis_y=0.02,
                    spine1_pitch=12, spine2_pitch=8, spine3_pitch=4,
                    arm_L_fwd=18, arm_R_fwd=-15, arm_L_out=14, arm_R_out=14,
                    elbow_L_bend=45, elbow_R_bend=45, grip_L=0.4, grip_R=0.4,
                    foot_L_x=0.155, foot_L_y=-0.12, foot_L_yaw=8,
                    foot_R_x=-0.155, foot_R_y=0.10, foot_R_yaw=-12, knee_L_x=0.3, knee_R_x=-0.3)
    with_face(s2, 'focus')
    s3 = make_state(pelvis_z=-0.055, pelvis_pitch=4, spine1_pitch=6, spine2_pitch=4,
                    arm_L_fwd=6, arm_R_fwd=-4, arm_L_out=8, arm_R_out=8, elbow_L_bend=25, elbow_R_bend=28,
                    grip_L=0.25, grip_R=0.25, foot_L_x=0.135, foot_L_y=-0.06, foot_L_yaw=8,
                    foot_R_x=-0.135, foot_R_y=0.06, foot_R_yaw=-10, knee_L_x=0.18, knee_R_x=-0.18)
    with_face(s3, 'focus')
    frames = keyclip(0.6, [(0.0, s0), (0.15, s1), (0.34, s2), (0.60, s3)])
    mk = [{'name': 'brake_start', 'time': 0.0, 'frame': 1},
          {'name': 'foot_plant_L', 'time': 0.34, 'frame': 1 + round(0.34 * 30)},
          {'name': 'settled', 'time': 0.60, 'frame': 1 + round(0.60 * 30)}]
    return frames, mk, 'run_f', 'combat_stance'
register('stop_f', 0.6, 'one_shot', 'in_place', 'base', 'run_f', 'combat_stance', builder=build_stop_f)


def build_turn(angle):
    # body turns in place around pelvis, root stays fixed; feet step/reposition
    dur = 0.6
    # start feet at rest-ish, end feet rotated by angle around origin at radius 0.11
    def foot_rot(side, s, yaw_deg):
        a = RAD(yaw_deg)
        x0 = s * 0.115; y0 = 0.01
        x = x0 * math.cos(a) - y0 * math.sin(a)
        y = x0 * math.sin(a) + y0 * math.cos(a)
        return x, y
    st0 = make_state(pelvis_z=-0.025, arm_L_out=5, arm_R_out=5, elbow_L_bend=12, elbow_R_bend=12,
                     foot_L_x=0.115, foot_R_x=-0.115, foot_L_yaw=0, foot_R_yaw=0)
    lead = 'R' if angle > 0 else 'L'   # pivot on opposite foot; leading foot steps
    # mid step: lead foot lifts and moves halfway around
    if angle > 0:
        # turning left (+90): right foot steps forward/around then left pivots
        mid = make_state(pelvis_z=-0.07, pelvis_yaw=angle * 0.45, spine1_yaw=-angle * 0.12, spine2_yaw=-angle * 0.10,
                         head_yaw=-angle * 0.15, arm_L_fwd=-12, arm_R_fwd=16, arm_L_out=12, arm_R_out=12,
                         elbow_L_bend=28, elbow_R_bend=32, grip_L=0.3, grip_R=0.3)
        # feet: right lifts arcs, left planted
        xr, yr = foot_rot('R', -1, angle * 0.45)
        mid['foot_R_x'] = xr + 0.02; mid['foot_R_y'] = yr - 0.06; mid['foot_R_z'] = 0.18
        mid['foot_R_yaw'] = angle * 0.45; mid['foot_R_pitch'] = -8
        mid['foot_L_x'] = 0.115; mid['foot_L_y'] = 0.01; mid['foot_L_yaw'] = 0
        end = make_state(pelvis_z=-0.03, pelvis_yaw=angle, spine1_yaw=0, head_yaw=0,
                         arm_L_out=5, arm_R_out=5, elbow_L_bend=14, elbow_R_bend=14)
        xl, yl = foot_rot('L', 1, angle); xr, yr = foot_rot('R', -1, angle)
        end['foot_L_x'] = xl; end['foot_L_y'] = yl; end['foot_L_yaw'] = angle
        end['foot_R_x'] = xr; end['foot_R_y'] = yr; end['foot_R_yaw'] = angle
        mid2 = make_state(pelvis_z=-0.08, pelvis_yaw=angle * 0.9, spine1_yaw=4, spine2_yaw=3,
                          arm_L_fwd=8, arm_R_fwd=-8, arm_L_out=10, arm_R_out=10,
                          elbow_L_bend=25, elbow_R_bend=25)
        mid2['foot_R_x'] = xr; mid2['foot_R_y'] = yr; mid2['foot_R_yaw'] = angle
        # left lifts to final
        xl2, yl2 = foot_rot('L', 1, angle * 0.9)
        mid2['foot_L_x'] = xl2; mid2['foot_L_y'] = yl2; mid2['foot_L_z'] = 0.16
        mid2['foot_L_yaw'] = angle * 0.9; mid2['foot_L_pitch'] = -6
    else:
        mid = make_state(pelvis_z=-0.07, pelvis_yaw=angle * 0.45, spine1_yaw=-angle * 0.12, spine2_yaw=-angle * 0.10,
                         head_yaw=-angle * 0.15, arm_L_fwd=16, arm_R_fwd=-12, arm_L_out=12, arm_R_out=12,
                         elbow_L_bend=28, elbow_R_bend=32, grip_L=0.3, grip_R=0.3)
        xl, yl = foot_rot('L', 1, angle * 0.45)
        mid['foot_L_x'] = xl - 0.02; mid['foot_L_y'] = yl - 0.06; mid['foot_L_z'] = 0.18
        mid['foot_L_yaw'] = angle * 0.45; mid['foot_L_pitch'] = -8
        mid['foot_R_x'] = -0.115; mid['foot_R_y'] = 0.01; mid['foot_R_yaw'] = 0
        end = make_state(pelvis_z=-0.03, pelvis_yaw=angle, spine1_yaw=0, head_yaw=0,
                         arm_L_out=5, arm_R_out=5, elbow_L_bend=14, elbow_R_bend=14)
        xl, yl = foot_rot('L', 1, angle); xr, yr = foot_rot('R', -1, angle)
        end['foot_L_x'] = xl; end['foot_L_y'] = yl; end['foot_L_yaw'] = angle
        end['foot_R_x'] = xr; end['foot_R_y'] = yr; end['foot_R_yaw'] = angle
        mid2 = make_state(pelvis_z=-0.08, pelvis_yaw=angle * 0.9, spine1_yaw=-4, spine2_yaw=-3,
                          arm_L_fwd=-8, arm_R_fwd=8, arm_L_out=10, arm_R_out=10,
                          elbow_L_bend=25, elbow_R_bend=25)
        mid2['foot_L_x'] = xl; mid2['foot_L_y'] = yl; mid2['foot_L_yaw'] = angle
        xr2, yr2 = foot_rot('R', -1, angle * 0.9)
        mid2['foot_R_x'] = xr2; mid2['foot_R_y'] = yr2; mid2['foot_R_z'] = 0.16
        mid2['foot_R_yaw'] = angle * 0.9; mid2['foot_R_pitch'] = -6
    for st in (st0, mid, mid2, end):
        with_face(st, 'focus')
    frames = keyclip(dur, [(0.0, st0), (0.20, mid), (0.42, mid2), (0.60, end)])
    mk = [{'name': f'foot_{lead}_lift', 'frame': 1 + round(0.20 * 30), 'time': 0.20},
          {'name': 'foot_plant', 'frame': 1 + round(0.42 * 30), 'time': 0.42},
          {'name': 'turn_complete', 'frame': len(frames), 'time': dur}]
    return frames, mk, 'stand_facing_forward', f'stand_facing_{"left" if angle > 0 else "right"}_90'
register('turn_l90', 0.6, 'one_shot', 'in_place', 'base', 'stand_facing_forward', 'stand_facing_left_90', builder=lambda: build_turn(90.0))
register('turn_r90', 0.6, 'one_shot', 'in_place', 'base', 'stand_facing_forward', 'stand_facing_right_90', builder=lambda: build_turn(-90.0))


def build_pivot(angle):
    dur = 0.8
    def frot(side, s, yaw_deg):
        a = RAD(yaw_deg); x0 = s * 0.13; y0 = 0.01
        return x0 * math.cos(a) - y0 * math.sin(a), x0 * math.sin(a) + y0 * math.cos(a)
    st0 = make_state(pelvis_z=-0.05, pelvis_pitch=5, arm_L_out=8, arm_R_out=8, elbow_L_bend=20, elbow_R_bend=20)
    # crouch, plant pivot foot, swing other foot around; arms whip opposite
    s1 = make_state(pelvis_z=-0.14, pelvis_pitch=10, pelvis_yaw=angle * 0.20, spine1_yaw=angle * 0.10,
                    spine2_yaw=angle * 0.10, arm_L_fwd=18 if angle > 0 else -18, arm_R_fwd=-18 if angle > 0 else 18,
                    arm_L_out=15, arm_R_out=15, elbow_L_bend=45, elbow_R_bend=45, grip_L=0.4, grip_R=0.4)
    if angle > 0:
        s1['foot_R_x'] = -0.13; s1['foot_R_y'] = 0.15; s1['foot_R_z'] = 0.17; s1['foot_R_yaw'] = 20
        s1['foot_L_x'] = 0.14; s1['foot_L_y'] = 0.0; s1['foot_L_yaw'] = 20
    else:
        s1['foot_L_x'] = 0.13; s1['foot_L_y'] = 0.15; s1['foot_L_z'] = 0.17; s1['foot_L_yaw'] = -20
        s1['foot_R_x'] = -0.14; s1['foot_R_y'] = 0.0; s1['foot_R_yaw'] = -20
    s2 = make_state(pelvis_z=-0.11, pelvis_pitch=8, pelvis_yaw=angle * 0.62, spine1_yaw=angle * 0.12,
                    spine2_yaw=angle * 0.10, arm_L_fwd=10 if angle > 0 else -10, arm_R_fwd=-10 if angle > 0 else 10,
                    arm_L_out=14, arm_R_out=14, elbow_L_bend=40, elbow_R_bend=40, grip_L=0.35, grip_R=0.35)
    xl, yl = frot('L', 1, angle * 0.62); xr, yr = frot('R', -1, angle * 0.62)
    s2['foot_L_x'] = xl; s2['foot_L_y'] = yl; s2['foot_L_yaw'] = angle * 0.62
    s2['foot_R_x'] = xr; s2['foot_R_y'] = yr; s2['foot_R_yaw'] = angle * 0.62
    # finish pivot foot lifted/replant
    s3 = make_state(pelvis_z=-0.09, pelvis_pitch=5, pelvis_yaw=angle * 0.92, spine1_yaw=-angle * 0.08,
                    arm_L_out=9, arm_R_out=9, elbow_L_bend=25, elbow_R_bend=25)
    xl, yl = frot('L', 1, angle * 0.92); xr, yr = frot('R', -1, angle * 0.92)
    s3['foot_L_x'] = xl; s3['foot_L_y'] = yl; s3['foot_L_yaw'] = angle * 0.92
    s3['foot_R_x'] = xr; s3['foot_R_y'] = yr; s3['foot_R_yaw'] = angle * 0.92
    s3['foot_L_z'] = 0.14 if angle > 0 else 0.095
    s3['foot_R_z'] = 0.14 if angle < 0 else 0.095
    end = make_state(pelvis_z=-0.04, pelvis_yaw=angle, pelvis_pitch=4, arm_L_out=6, arm_R_out=6,
                     elbow_L_bend=16, elbow_R_bend=16, grip_L=0.25, grip_R=0.25)
    xl, yl = frot('L', 1, angle); xr, yr = frot('R', -1, angle)
    end['foot_L_x'] = xl; end['foot_L_y'] = yl; end['foot_L_yaw'] = angle
    end['foot_R_x'] = xr; end['foot_R_y'] = yr; end['foot_R_yaw'] = angle
    for st in (st0, s1, s2, s3, end):
        with_face(st, 'focus')
    frames = keyclip(dur, [(0.0, st0), (0.16, s1), (0.36, s2), (0.60, s3), (0.80, end)])
    mk = [{'name': 'pivot_plant', 'frame': 1 + round(0.16 * 30), 'time': 0.16},
          {'name': 'pivot_cross', 'frame': 1 + round(0.36 * 30), 'time': 0.36},
          {'name': 'pivot_complete', 'frame': len(frames), 'time': dur}]
    return frames, mk, 'run_f', f'run_facing_{"back_left" if angle > 0 else "back_right"}'
register('pivot_l180', 0.8, 'one_shot', 'in_place', 'base', 'run_f', 'run_reversed_left', builder=lambda: build_pivot(180.0))
register('pivot_r180', 0.8, 'one_shot', 'in_place', 'base', 'run_f', 'run_reversed_right', builder=lambda: build_pivot(-180.0))


def build_jump_start():
    s0 = make_state(pelvis_z=-0.03, spine1_pitch=2, arm_L_out=5, arm_R_out=5, elbow_L_bend=12, elbow_R_bend=12, grip_L=0.2, grip_R=0.2)
    s1 = make_state(pelvis_z=-0.26, pelvis_pitch=12, spine1_pitch=16, spine2_pitch=12,
                    arm_L_fwd=-38, arm_R_fwd=-38, arm_L_out=14, arm_R_out=14, elbow_L_bend=50, elbow_R_bend=50,
                    grip_L=0.5, grip_R=0.5, foot_L_x=0.13, foot_R_x=-0.13, foot_L_yaw=6, foot_R_yaw=-6)
    s2 = make_state(pelvis_z=0.04, pelvis_pitch=2, spine1_pitch=4, spine2_pitch=2,
                    arm_L_fwd=70, arm_R_fwd=70, arm_L_out=16, arm_R_out=16, elbow_L_bend=25, elbow_R_bend=25,
                    grip_L=0.3, grip_R=0.3, leg_L_mode=1, leg_R_mode=1,
                    foot_L_x=0.13, foot_L_y=-0.02, foot_L_z=0.14, foot_L_pitch=22,
                    foot_R_x=-0.13, foot_R_y=0.02, foot_R_z=0.14, foot_R_pitch=22)
    s3 = make_state(pelvis_z=0.18, pelvis_pitch=-2, spine1_pitch=-4, spine2_pitch=-4,
                    arm_L_fwd=105, arm_R_fwd=95, arm_L_out=22, arm_R_out=20, elbow_L_bend=20, elbow_R_bend=24,
                    leg_L_mode=0, leg_R_mode=0, thigh_L_pitch=-12, thigh_R_pitch=-8, calf_L_bend=18, calf_R_bend=12,
                    foot_L_fk_pitch=24, foot_R_fk_pitch=20, grip_L=0.35, grip_R=0.35)
    for st in (s0, s1, s2, s3):
        with_face(st, 'focus')
    frames = keyclip(0.7, [(0.0, s0), (0.24, s1), (0.48, s2), (0.7, s3)])
    mk = [{'name': 'crouch', 'time': 0.24, 'frame': 1 + round(0.24 * 30)},
          {'name': 'takeoff', 'time': 0.48, 'frame': 1 + round(0.48 * 30)},
          {'name': 'airborne', 'time': 0.7, 'frame': len(frames)}]
    return frames, mk, 'stand', 'jump_air'
register('jump_start', 0.7, 'one_shot', 'in_place', 'base', 'stand', 'jump_air', builder=build_jump_start)


def build_jump_air():
    dur = 0.6; T = dur
    def fn(t, u):
        w = 2 * math.pi * u
        st = make_state()
        st['pelvis_z'] = 0.12 + 0.02 * math.sin(w)
        st['pelvis_pitch'] = -3.0
        st['spine1_pitch'] = -3.0 + 1.0 * math.sin(w)
        st['spine2_pitch'] = -2.0
        st['head_pitch'] = 4.0
        st['leg_L_mode'] = 0.0; st['leg_R_mode'] = 0.0
        st['thigh_L_pitch'] = -18.0 + 3.0 * math.sin(w)
        st['thigh_R_pitch'] = -6.0 - 3.0 * math.sin(w)
        st['calf_L_bend'] = 32.0 + 4.0 * math.sin(w)
        st['calf_R_bend'] = 22.0 + 4.0 * math.sin(w)
        st['foot_L_fk_pitch'] = 18.0; st['foot_R_fk_pitch'] = 14.0
        st['arm_L_mode'] = 0.0; st['arm_R_mode'] = 0.0
        st['arm_L_fwd'] = 75.0 + 4.0 * math.sin(w); st['arm_R_fwd'] = 65.0 - 4.0 * math.sin(w)
        st['arm_L_out'] = 26.0; st['arm_R_out'] = 24.0
        st['elbow_L_bend'] = 32.0; st['elbow_R_bend'] = 36.0
        st['grip_L'] = 0.35; st['grip_R'] = 0.35
        st['hair1_pitch'] = -14.0 + 3.0 * math.sin(w)
        st['hair2_pitch'] = -10.0 + 3.0 * math.sin(w - 0.5)
        with_face(st, 'focus')
        return st
    frames = sample_proc(dur, fn)
    frames[-1] = (frames[-1][0], frames[0][1])
    return frames, [{'name': 'apex_wobble', 'frame': 1}], 'jump_air', 'jump_air'
register('jump_air', 0.6, 'loop', 'in_place', 'base', 'jump_air', 'jump_air', builder=build_jump_air)


def build_jump_land():
    s0 = make_state(pelvis_z=0.06, leg_L_mode=0, leg_R_mode=0, thigh_L_pitch=-10, thigh_R_pitch=-8,
                    calf_L_bend=15, calf_R_bend=12, foot_L_fk_pitch=10, foot_R_fk_pitch=10,
                    arm_L_fwd=45, arm_R_fwd=40, arm_L_out=22, arm_R_out=20, elbow_L_bend=35, elbow_R_bend=35)
    s1 = make_state(pelvis_z=-0.22, pelvis_pitch=12, spine1_pitch=14, spine2_pitch=10,
                    arm_L_fwd=25, arm_R_fwd=20, arm_L_out=18, arm_R_out=18, elbow_L_bend=50, elbow_R_bend=48,
                    foot_L_x=0.13, foot_R_x=-0.13, foot_L_yaw=6, foot_R_yaw=-6, knee_L_x=0.2, knee_R_x=-0.2)
    s2 = make_state(pelvis_z=-0.10, pelvis_pitch=6, spine1_pitch=7, spine2_pitch=5,
                    arm_L_fwd=8, arm_R_fwd=4, arm_L_out=10, arm_R_out=10, elbow_L_bend=28, elbow_R_bend=28,
                    foot_L_x=0.12, foot_R_x=-0.12, foot_L_yaw=4, foot_R_yaw=-4)
    s3 = make_state(pelvis_z=-0.02, pelvis_pitch=2, spine1_pitch=2, arm_L_out=5, arm_R_out=5,
                    elbow_L_bend=12, elbow_R_bend=12, grip_L=0.2, grip_R=0.2)
    for st in (s0, s1, s2, s3):
        with_face(st, 'focus')
    frames = keyclip(0.7, [(0.0, s0), (0.16, s1), (0.4, s2), (0.7, s3)])
    mk = [{'name': 'impact', 'time': 0.16, 'frame': 1 + round(0.16 * 30)},
          {'name': 'absorb', 'time': 0.25, 'frame': 1 + round(0.25 * 30)},
          {'name': 'recovered', 'time': 0.7, 'frame': len(frames)}]
    return frames, mk, 'jump_air', 'stand'
register('jump_land', 0.7, 'one_shot', 'in_place', 'base', 'jump_air', 'stand', builder=build_jump_land)


def build_fall():
    dur = 0.7; T = dur
    def fn(t, u):
        w = 2 * math.pi * u
        st = make_state()
        st['pelvis_z'] = 0.05 + 0.015 * math.sin(w)
        st['pelvis_pitch'] = 8.0
        st['spine1_pitch'] = 6.0 + 1.5 * math.sin(w)
        st['spine2_pitch'] = 5.0
        st['neck_pitch'] = 8.0; st['head_pitch'] = -12.0
        st['leg_L_mode'] = 0.0; st['leg_R_mode'] = 0.0
        st['thigh_L_pitch'] = 10.0 + 3.0 * math.sin(w)
        st['thigh_R_pitch'] = -4.0 - 3.0 * math.sin(w)
        st['calf_L_bend'] = 28.0 + 4.0 * math.sin(w)
        st['calf_R_bend'] = 46.0 - 4.0 * math.sin(w)
        st['calf_L_roll'] = 4.0; st['calf_R_roll'] = -5.0
        st['foot_L_fk_pitch'] = 28.0; st['foot_R_fk_pitch'] = 22.0
        st['arm_L_mode'] = 0.0; st['arm_R_mode'] = 0.0
        st['arm_L_fwd'] = 40.0 + 6.0 * math.sin(w); st['arm_R_fwd'] = 55.0 - 6.0 * math.sin(w)
        st['arm_L_out'] = 48.0; st['arm_R_out'] = 42.0
        st['elbow_L_bend'] = 55.0; st['elbow_R_bend'] = 65.0
        st['grip_L'] = 0.15; st['grip_R'] = 0.15
        st['hair1_pitch'] = -30.0 + 4.0 * math.sin(w)
        st['hair2_pitch'] = -24.0 + 5.0 * math.sin(w - 0.5)
        st['hair3_pitch'] = -18.0 + 5.0 * math.sin(w - 1.0)
        with_face(st, 'surprise', brow_raise_L=0.5, brow_raise_R=0.5, jaw_open=0.25)
        return st
    frames = sample_proc(dur, fn)
    frames[-1] = (frames[-1][0], frames[0][1])
    return frames, [{'name': 'fall_wobble', 'frame': 1}], 'fall_air', 'fall_air'
register('fall', 0.7, 'loop', 'in_place', 'base', 'fall_air', 'fall_air', builder=build_fall)


def build_land_heavy():
    s0 = make_state(pelvis_z=0.08, leg_L_mode=0, leg_R_mode=0, thigh_L_pitch=-8, thigh_R_pitch=-8,
                    calf_L_bend=20, calf_R_bend=20, foot_L_fk_pitch=15, foot_R_fk_pitch=15,
                    arm_L_fwd=50, arm_R_fwd=50, arm_L_out=25, arm_R_out=25, elbow_L_bend=40, elbow_R_bend=40)
    s1 = make_state(pelvis_z=-0.38, pelvis_pitch=16, spine1_pitch=20, spine2_pitch=16, spine3_pitch=8,
                    arm_L_fwd=35, arm_R_fwd=35, arm_L_out=30, arm_R_out=30, elbow_L_bend=35, elbow_R_bend=35,
                    grip_L=0.3, grip_R=0.3, foot_L_x=0.18, foot_R_x=-0.18, foot_L_y=-0.04, foot_R_y=0.03,
                    foot_L_yaw=10, foot_R_yaw=-10, knee_L_x=0.35, knee_R_x=-0.35, knee_L_y=-1.0, knee_R_y=-1.0,
                    head_pitch=14)
    # right hand braces ground briefly
    s2 = make_state(pelvis_z=-0.42, pelvis_pitch=18, spine1_pitch=22, spine2_pitch=18, spine3_pitch=10,
                    arm_L_fwd=40, arm_L_out=32, elbow_L_bend=42, grip_L=0.6,
                    arm_R_mode=1, hand_R_x=-0.18, hand_R_y=-0.36, hand_R_z=0.38,
                    pole_R_x=-0.45, pole_R_y=0.15, pole_R_z=-0.20, wrist_R_pitch=-55, grip_R=0.2,
                    head_pitch=16, foot_L_x=0.18, foot_R_x=-0.18, foot_L_y=-0.04, foot_R_y=0.03,
                    foot_L_yaw=10, foot_R_yaw=-10, knee_L_x=0.35, knee_R_x=-0.35, knee_L_y=-1.0, knee_R_y=-1.0)
    s3 = make_state(pelvis_z=-0.20, pelvis_pitch=10, spine1_pitch=12, spine2_pitch=8, spine3_pitch=4,
                    arm_L_fwd=12, arm_R_fwd=8, arm_L_out=14, arm_R_out=14, elbow_L_bend=30, elbow_R_bend=30,
                    foot_L_x=0.16, foot_R_x=-0.16, foot_L_y=-0.03, foot_R_y=0.03, foot_L_yaw=8, foot_R_yaw=-8,
                    knee_L_x=0.25, knee_R_x=-0.25, grip_L=0.25, grip_R=0.25)
    s4 = make_state(pelvis_z=-0.03, spine1_pitch=3, arm_L_out=6, arm_R_out=6, elbow_L_bend=15, elbow_R_bend=15,
                    grip_L=0.2, grip_R=0.2)
    for st in (s0, s1, s2, s3, s4):
        with_face(st, 'pain', brow_lower_L=0.6, brow_lower_R=0.6)
    frames = keyclip(0.9, [(0.0, s0), (0.16, s1), (0.30, s2), (0.55, s3), (0.9, s4)])
    mk = [{'name': 'heavy_impact', 'time': 0.16, 'frame': 1 + round(0.16 * 30)},
          {'name': 'hand_brace', 'time': 0.30, 'frame': 1 + round(0.30 * 30)},
          {'name': 'recovered', 'time': 0.9, 'frame': len(frames)}]
    return frames, mk, 'fall_air', 'stand'
register('land_heavy', 0.9, 'one_shot', 'in_place', 'base', 'fall_air', 'stand', builder=build_land_heavy)


def build_dash(direction_key):
    dur = 0.5
    dx, dy = DIRS[direction_key]
    st0 = make_state(pelvis_z=-0.10, pelvis_pitch=6, spine1_pitch=8, spine2_pitch=6,
                     arm_L_fwd=-20, arm_R_fwd=-20, arm_L_out=16, arm_R_out=16, elbow_L_bend=40, elbow_R_bend=40,
                     grip_L=0.5, grip_R=0.5)
    # dash lunge: body low, leaning into direction, legs split
    lean_fwd = 28.0 if direction_key == 'f' else (-16.0 if direction_key == 'b' else 8.0)
    lean_side = 0.0
    if direction_key == 'l': lean_side = 22.0
    if direction_key == 'r': lean_side = -22.0
    if direction_key in ('fl', 'bl'): lean_fwd = 16.0; lean_side = 12.0
    if direction_key in ('fr', 'br'): lean_fwd = 16.0; lean_side = -12.0
    st1 = make_state(pelvis_z=-0.20, pelvis_pitch=10, pelvis_yaw=10 if dx > 0 else (-10 if dx < 0 else 0),
                     spine1_pitch=lean_fwd * 0.5, spine1_roll=lean_side * 0.5,
                     spine2_pitch=lean_fwd * 0.35, spine2_roll=lean_side * 0.35,
                     spine3_pitch=lean_fwd * 0.15, spine3_roll=lean_side * 0.15,
                     arm_L_fwd=-45 if direction_key == 'f' else 15, arm_R_fwd=-45 if direction_key == 'f' else 15,
                     arm_L_out=26, arm_R_out=26, elbow_L_bend=35, elbow_R_bend=35, grip_L=0.6, grip_R=0.6,
                     head_pitch=-lean_fwd * 0.15)
    # legs: one forward, one trailing using IK in character frame
    if direction_key == 'f':
        st1['foot_L_x'] = 0.13; st1['foot_L_y'] = -0.26; st1['foot_L_pitch'] = -12; st1['foot_L_z'] = 0.10
        st1['foot_R_x'] = -0.13; st1['foot_R_y'] = 0.32; st1['foot_R_pitch'] = 35; st1['foot_R_z'] = 0.16
        st1['toe_R_pitch'] = -35
    elif direction_key == 'b':
        st1['foot_R_x'] = -0.13; st1['foot_R_y'] = 0.26; st1['foot_R_pitch'] = 12; st1['foot_R_z'] = 0.10
        st1['foot_L_x'] = 0.13; st1['foot_L_y'] = -0.30; st1['foot_L_pitch'] = -30; st1['foot_L_z'] = 0.14
        st1['toe_L_pitch'] = 30
    elif direction_key == 'l':
        st1['foot_L_x'] = 0.34; st1['foot_L_y'] = -0.02; st1['foot_L_pitch'] = 0; st1['foot_L_yaw'] = 25
        st1['foot_R_x'] = -0.16; st1['foot_R_y'] = 0.06; st1['foot_R_yaw'] = 35; st1['foot_R_z'] = 0.13
        st1['foot_R_pitch'] = 20
    elif direction_key == 'r':
        st1['foot_R_x'] = -0.34; st1['foot_R_y'] = -0.02; st1['foot_R_pitch'] = 0; st1['foot_R_yaw'] = -25
        st1['foot_L_x'] = 0.16; st1['foot_L_y'] = 0.06; st1['foot_L_yaw'] = -35; st1['foot_L_z'] = 0.13
        st1['foot_L_pitch'] = 20
    else:
        st1['foot_L_x'] = 0.20 + dx * 0.15; st1['foot_L_y'] = -0.06 + dy * 0.20; st1['foot_L_yaw'] = (25 if dx > 0 else -25)
        st1['foot_R_x'] = -0.20 + dx * 0.10; st1['foot_R_y'] = 0.08 + dy * 0.15; st1['foot_R_z'] = 0.13
        st1['foot_R_pitch'] = 20
    st2 = make_state(pelvis_z=-0.12, pelvis_pitch=4, spine1_pitch=lean_fwd * 0.25, spine1_roll=lean_side * 0.25,
                     spine2_pitch=lean_fwd * 0.18, spine2_roll=lean_side * 0.18,
                     arm_L_fwd=-10 if direction_key == 'f' else 6, arm_R_fwd=-10 if direction_key == 'f' else 6,
                     arm_L_out=12, arm_R_out=12, elbow_L_bend=28, elbow_R_bend=28, grip_L=0.35, grip_R=0.35,
                     foot_L_x=0.14, foot_R_x=-0.14, foot_L_y=-0.03, foot_R_y=0.04,
                     foot_L_yaw=10 if direction_key in ('l', 'fl', 'bl') else (-10 if direction_key in ('r', 'fr', 'br') else 0),
                     foot_R_yaw=10 if direction_key in ('l', 'fl', 'bl') else (-10 if direction_key in ('r', 'fr', 'br') else 0))
    for st in (st0, st1, st2):
        with_face(st, 'focus')
    frames = keyclip(dur, [(0.0, st0), (0.14, st1), (0.30, st1), (0.5, st2)])
    add_root_motion(frames, dx, dy, 2.0)
    mk = [{'name': 'dash_start', 'frame': 1, 'time': 0.0},
          {'name': 'dash_burst', 'frame': 1 + round(0.14 * 30), 'time': 0.14},
          {'name': 'dash_end', 'frame': len(frames), 'time': dur}]
    return frames, mk, 'stand', 'dash_ready'
for dk in ('f', 'b', 'l', 'r'):
    dx, dy = DIRS[dk]
    register(f'dash_{dk}', 0.5, 'one_shot', 'root_motion', 'base', 'stand', 'dash_ready',
             root_vec=[round(dx * 2.0, 4), round(dy * 2.0, 4), 0.0], builder=lambda dk=dk: build_dash(dk))


def build_blink_out():
    s0 = make_state(pelvis_z=-0.02, spine1_pitch=2, arm_L_out=5, arm_R_out=5, elbow_L_bend=12, elbow_R_bend=12)
    s1 = make_state(pelvis_z=-0.14, pelvis_pitch=8, spine1_pitch=12, spine2_pitch=10, neck_pitch=8, head_pitch=10,
                    arm_L_fwd=28, arm_R_fwd=28, arm_L_out=-2, arm_R_out=-2, elbow_L_bend=78, elbow_R_bend=78,
                    grip_L=0.6, grip_R=0.6, foot_L_x=0.11, foot_R_x=-0.11)
    s2 = make_state(pelvis_z=-0.24, pelvis_pitch=14, spine1_pitch=18, spine2_pitch=14, spine3_pitch=8,
                    neck_pitch=14, head_pitch=18, arm_L_fwd=38, arm_R_fwd=38, arm_L_out=-4, arm_R_out=-4,
                    elbow_L_bend=95, elbow_R_bend=95, grip_L=0.8, grip_R=0.8,
                    foot_L_x=0.10, foot_R_x=-0.10, knee_L_x=0.2, knee_R_x=-0.2)
    with_face(s0, 'focus'); with_face(s1, 'focus', squint_L=0.7, squint_R=0.7); with_face(s2, 'focus', squint_L=1.0, squint_R=1.0, blink_L=0.7, blink_R=0.7)
    frames = keyclip(0.4, [(0.0, s0), (0.14, s1), (0.32, s2), (0.4, s2)])
    mk = [{'name': 'blink_anticipation', 'time': 0.14, 'frame': 1 + round(0.14 * 30)},
          {'name': 'blink_vanish', 'time': 0.4, 'frame': len(frames)}]
    return frames, mk, 'stand', 'blink_vanish'
register('blink_out', 0.4, 'one_shot', 'in_place', 'base', 'stand', 'blink_vanish', builder=build_blink_out)


def build_blink_in():
    s0 = make_state(pelvis_z=-0.26, pelvis_pitch=14, spine1_pitch=18, spine2_pitch=14, spine3_pitch=8,
                    neck_pitch=14, head_pitch=18, arm_L_fwd=38, arm_R_fwd=38, arm_L_out=-4, arm_R_out=-4,
                    elbow_L_bend=95, elbow_R_bend=95, grip_L=0.8, grip_R=0.8,
                    foot_L_x=0.10, foot_R_x=-0.10, knee_L_x=0.2, knee_R_x=-0.2)
    # reappear with a sharp flinch/step plant then rise
    s1 = make_state(pelvis_z=-0.18, pelvis_pitch=8, spine1_pitch=10, spine2_pitch=8, head_pitch=-4,
                    arm_L_fwd=25, arm_R_fwd=25, arm_L_out=14, arm_R_out=14, elbow_L_bend=55, elbow_R_bend=55,
                    grip_L=0.4, grip_R=0.4, foot_L_x=0.13, foot_L_y=-0.04, foot_L_yaw=8,
                    foot_R_x=-0.14, foot_R_y=0.05, foot_R_yaw=-12)
    s2 = make_state(pelvis_z=-0.08, pelvis_pitch=4, spine1_pitch=4, spine2_pitch=2,
                    arm_L_fwd=6, arm_R_fwd=4, arm_L_out=8, arm_R_out=8, elbow_L_bend=25, elbow_R_bend=25,
                    grip_L=0.25, grip_R=0.25, foot_L_x=0.13, foot_L_y=-0.04, foot_L_yaw=8,
                    foot_R_x=-0.14, foot_R_y=0.05, foot_R_yaw=-12)
    s3 = make_state(pelvis_z=-0.03, spine1_pitch=2, arm_L_out=5, arm_R_out=5, elbow_L_bend=12, elbow_R_bend=12,
                    grip_L=0.2, grip_R=0.2, foot_L_x=0.12, foot_L_y=-0.02, foot_R_x=-0.12, foot_R_y=0.03)
    with_face(s0, 'focus', blink_L=0.8, blink_R=0.8); with_face(s1, 'surprise', jaw_open=0.25, brow_raise_L=0.6, brow_raise_R=0.6)
    with_face(s2, 'focus'); with_face(s3, 'focus')
    frames = keyclip(0.4, [(0.0, s0), (0.10, s1), (0.26, s2), (0.4, s3)])
    mk = [{'name': 'blink_appear', 'time': 0.0, 'frame': 1},
          {'name': 'blink_foot_plant', 'time': 0.10, 'frame': 1 + round(0.10 * 30)},
          {'name': 'blink_settle', 'time': 0.4, 'frame': len(frames)}]
    return frames, mk, 'blink_appear', 'stand'
register('blink_in', 0.4, 'one_shot', 'in_place', 'base', 'blink_appear', 'stand', builder=build_blink_in)


# placeholder for remaining clips filled below

# ----------------------------------------------------------------------------
# Combat & ability clips
# ----------------------------------------------------------------------------
SOLVER = None

def combat_base(pelvis_z=-0.075, yaw=12.0, face='focus'):
    st = make_state(
        pelvis_z=pelvis_z, pelvis_yaw=yaw, pelvis_pitch=4.0,
        spine1_pitch=5.0, spine1_yaw=-5.0, spine2_pitch=3.0, spine2_yaw=-4.0, spine3_yaw=-2.0,
        head_yaw=4.0, head_pitch=-1.0,
        foot_L_x=0.145, foot_L_y=-0.07, foot_L_yaw=12.0,
        foot_R_x=-0.155, foot_R_y=0.09, foot_R_yaw=-16.0,
        knee_L_x=0.25, knee_R_x=-0.25,
        arm_L_mode=1.0, hand_L_x=0.23, hand_L_y=-0.34, hand_L_z=1.20,
        pole_L_x=0.55, pole_L_y=0.30, pole_L_z=-0.20, wrist_L_pitch=-55.0, grip_L=0.55,
        arm_R_mode=1.0, hand_R_x=-0.30, hand_R_y=-0.28, hand_R_z=1.08,
        pole_R_x=-0.55, pole_R_y=0.30, pole_R_z=-0.25, wrist_R_pitch=-25.0, grip_R=0.42,
    )
    with_face(st, face)
    return st


def solve_hand_palm(state, target, side='R', palm_local=Vector((0.0, 0.062, 0.0)), iters=5):
    """Adjust hand_<side> IK target so the palm centre reaches target while keeping other pose params."""
    st = dict(state)
    st['face'] = dict(state.get('face', {}))
    tgt = Vector(target)
    # first guess: offset back toward shoulder
    wrist = tgt.copy()
    for _ in range(iters):
        st[f'hand_{side}_x'] = wrist.x; st[f'hand_{side}_y'] = wrist.y; st[f'hand_{side}_z'] = wrist.z
        apply_state(SOLVER, st)
        palm = SOLVER.M[f'hand.{side}'] @ palm_local
        err = tgt - palm
        wrist = wrist + err
        if err.length < 0.004:
            break
    st[f'hand_{side}_x'] = wrist.x; st[f'hand_{side}_y'] = wrist.y; st[f'hand_{side}_z'] = wrist.z
    return st


def cell_center_world(state):
    st = dict(state); st['face'] = {}
    apply_state(SOLVER, st)
    L = SOLVER.length['prop_cell']
    return SOLVER.M['prop_cell'] @ Vector((0.0, L * 0.5, 0.0))


def build_melee(index):
    dur = 0.8 if index in (1, 2) else 0.9
    base = combat_base()
    # windup / strike poses via IK targets
    if index == 1:
        wind = dict(base); wind['face'] = {}
        wind.update(pelvis_z=-0.09, pelvis_yaw=-18, spine1_yaw=-12, spine2_yaw=-10, spine3_yaw=-8,
                    head_yaw=8, hand_L_x=-0.02, hand_L_y=-0.30, hand_L_z=1.56,
                    pole_L_x=0.45, pole_L_y=0.25, pole_L_z=-0.35, wrist_L_pitch=-20,
                    blade_extend=0.21,
                    hand_R_x=-0.32, hand_R_y=-0.18, hand_R_z=1.12, grip_L=0.72)
        with_face(wind, 'anger')
        mid = dict(base); mid['face'] = {}
        mid.update(pelvis_z=-0.12, pelvis_yaw=12, pelvis_y=-0.05,
                   spine1_pitch=10, spine1_yaw=10, spine2_pitch=8, spine2_yaw=10, spine3_yaw=8,
                   head_yaw=-4, hand_L_x=0.27, hand_L_y=-0.44, hand_L_z=1.28,
                   hand_R_x=-0.34, hand_R_y=-0.10, hand_R_z=1.05,
                   blade_extend=0.21, grip_L=0.78)
        with_face(mid, 'anger', jaw_open=0.12)
        end = dict(base); end['face'] = {}
        end.update(pelvis_z=-0.13, pelvis_yaw=24, pelvis_y=-0.04,
                   spine1_pitch=12, spine1_yaw=12, spine2_pitch=9, spine2_yaw=12, spine3_yaw=9,
                   head_yaw=-8, hand_L_x=0.38, hand_L_y=-0.33, hand_L_z=1.03,
                   hand_R_x=-0.34, hand_R_y=-0.05, hand_R_z=1.02,
                   blade_extend=0.21, grip_L=0.8)
        with_face(end, 'anger')
        rec = dict(base); rec['face'] = {}
        rec.update(pelvis_yaw=16, hand_L_x=0.27, hand_L_y=-0.34, hand_L_z=1.14,
                   blade_extend=0.0, grip_L=0.55)
        with_face(rec, 'focus')
        frames = keyclip(dur, [(0.0, base), (0.16, wind), (0.25, wind), (0.35, mid), (0.45, end), (0.64, rec), (dur, base)])
        mk = [{'name': 'blade_extend', 'time': 0.14, 'frame': 1 + round(0.14 * 30)},
              {'name': 'hit_window_start', 'time': 0.29, 'frame': 1 + round(0.29 * 30)},
              {'name': 'hit_window_end', 'time': 0.43, 'frame': 1 + round(0.43 * 30)},
              {'name': 'recovery_start', 'time': 0.56, 'frame': 1 + round(0.56 * 30)},
              {'name': 'blade_retract', 'time': 0.64, 'frame': 1 + round(0.64 * 30)}]
    elif index == 2:
        # reverse slash: low across left -> high reverse to the right
        wind = dict(base); wind['face'] = {}
        wind.update(pelvis_z=-0.12, pelvis_yaw=24, spine1_yaw=14, spine2_yaw=12, spine3_yaw=10,
                    spine1_pitch=8, head_yaw=-8, hand_L_x=0.34, hand_L_y=-0.38, hand_L_z=1.02,
                    hand_R_x=-0.27, hand_R_y=-0.20, hand_R_z=1.10,
                    blade_extend=0.21, grip_L=0.75, grip_R=0.5)
        with_face(wind, 'focus', jaw_open=0.08)
        mid = dict(base); mid['face'] = {}
        mid.update(pelvis_z=-0.10, pelvis_yaw=2, pelvis_y=-0.03,
                   spine1_pitch=6, spine1_yaw=0, spine2_yaw=0,
                   head_yaw=2, hand_L_x=0.20, hand_L_y=-0.46, hand_L_z=1.32,
                   hand_R_x=-0.34, hand_R_y=-0.12, hand_R_z=1.06,
                   blade_extend=0.21, grip_L=0.78)
        with_face(mid, 'anger')
        end = dict(base); end['face'] = {}
        end.update(pelvis_z=-0.07, pelvis_yaw=-22, pelvis_x=-0.035,
                   spine1_pitch=3, spine1_yaw=-12, spine2_yaw=-10, spine3_yaw=-8,
                   head_yaw=10, hand_L_x=-0.10, hand_L_y=-0.40, hand_L_z=1.42,
                   pole_L_x=0.45, pole_L_y=0.20, pole_L_z=-0.35,
                   hand_R_x=-0.36, hand_R_y=-0.1, hand_R_z=1.00,
                   blade_extend=0.21, grip_L=0.8)
        with_face(end, 'anger')
        rec = dict(base); rec['face'] = {}
        rec.update(pelvis_yaw=4, hand_L_x=0.16, hand_L_y=-0.36, hand_L_z=1.28,
                   blade_extend=0.0, grip_L=0.55)
        with_face(rec, 'focus')
        frames = keyclip(dur, [(0.0, base), (0.18, wind), (0.28, wind), (0.40, mid), (0.52, end), (0.68, rec), (dur, base)])
        mk = [{'name': 'blade_extend', 'time': 0.16, 'frame': 1 + round(0.16 * 30)},
              {'name': 'hit_window_start', 'time': 0.34, 'frame': 1 + round(0.34 * 30)},
              {'name': 'hit_window_end', 'time': 0.50, 'frame': 1 + round(0.50 * 30)},
              {'name': 'recovery_start', 'time': 0.62, 'frame': 1 + round(0.62 * 30)},
              {'name': 'blade_retract', 'time': 0.68, 'frame': 1 + round(0.68 * 30)}]
    else:
        # committed overhead finisher with deep lunge and hold
        wind = dict(base); wind['face'] = {}
        wind.update(pelvis_z=-0.15, pelvis_y=0.03, pelvis_yaw=8,
                    spine1_pitch=-8, spine2_pitch=-6, spine3_pitch=-4, head_pitch=-10,
                    hand_L_x=0.20, hand_L_y=-0.12, hand_L_z=1.72,
                    pole_L_x=0.55, pole_L_y=0.15, pole_L_z=-0.35, wrist_L_pitch=-10,
                    hand_R_x=-0.14, hand_R_y=-0.32, hand_R_z=1.32,
                    pole_R_x=-0.5, pole_R_y=0.3, pole_R_z=-0.2, wrist_R_pitch=-50,
                    blade_extend=0.21, grip_L=0.8, grip_R=0.4)
        with_face(wind, 'anger', brow_lower_L=1, brow_lower_R=1, jaw_open=0.15)
        mid = dict(base); mid['face'] = {}
        mid.update(pelvis_z=-0.22, pelvis_y=-0.06, pelvis_yaw=6,
                   spine1_pitch=18, spine2_pitch=14, spine3_pitch=8, head_pitch=10,
                   hand_L_x=0.18, hand_L_y=-0.46, hand_L_z=1.14,
                   hand_R_x=-0.30, hand_R_y=-0.16, hand_R_z=1.02,
                   blade_extend=0.21, grip_L=0.85)
        with_face(mid, 'anger', jaw_open=0.25)
        end = dict(base); end['face'] = {}
        end.update(pelvis_z=-0.26, pelvis_y=-0.07, pelvis_yaw=10, pelvis_pitch=8,
                   spine1_pitch=24, spine2_pitch=18, spine3_pitch=10, head_pitch=14,
                   hand_L_x=0.20, hand_L_y=-0.47, hand_L_z=1.00,
                   hand_R_x=-0.32, hand_R_y=-0.12, hand_R_z=0.98,
                   blade_extend=0.21, grip_L=0.88)
        with_face(end, 'anger')
        rec = dict(base); rec['face'] = {}
        rec.update(pelvis_z=-0.14, pelvis_y=-0.02, pelvis_yaw=12, spine1_pitch=12, spine2_pitch=9,
                   hand_L_x=0.25, hand_L_y=-0.34, hand_L_z=1.12, blade_extend=0.0, grip_L=0.6)
        with_face(rec, 'focus')
        frames = keyclip(dur, [(0.0, base), (0.22, wind), (0.34, wind), (0.46, mid), (0.56, end), (0.72, rec), (dur, base)])
        mk = [{'name': 'blade_extend', 'time': 0.18, 'frame': 1 + round(0.18 * 30)},
              {'name': 'hit_window_start', 'time': 0.40, 'frame': 1 + round(0.40 * 30)},
              {'name': 'hit_window_end', 'time': 0.60, 'frame': 1 + round(0.60 * 30)},
              {'name': 'recovery_start', 'time': 0.62, 'frame': 1 + round(0.62 * 30)},
              {'name': 'blade_retract', 'time': 0.72, 'frame': 1 + round(0.72 * 30)}]
    return frames, mk, 'combat_ready', 'combat_ready'
for i in (1, 2, 3):
    register(f'melee_{i}', 0.8 if i in (1, 2) else 0.9, 'one_shot', 'in_place', 'base', 'combat_ready', 'combat_ready',
             builder=lambda i=i: build_melee(i))


def ranged_aim_state():
    st = make_state(pelvis_z=-0.07, pelvis_pitch=4, pelvis_yaw=8,
                    spine1_pitch=4, spine1_yaw=-4, spine2_pitch=3, spine2_yaw=-3, head_yaw=3, head_pitch=-1,
                    foot_L_x=0.145, foot_L_y=-0.06, foot_L_yaw=11, foot_R_x=-0.155, foot_R_y=0.08, foot_R_yaw=-14,
                    knee_L_x=0.24, knee_R_x=-0.24,
                    arm_L_mode=1, hand_L_x=0.22, hand_L_y=-0.46, hand_L_z=1.34,
                    pole_L_x=0.48, pole_L_y=0.38, pole_L_z=-0.20, wrist_L_pitch=-8, grip_L=0.65,
                    arm_R_mode=1, hand_R_x=0.02, hand_R_y=-0.34, hand_R_z=1.22,
                    pole_R_x=-0.45, pole_R_y=0.28, pole_R_z=-0.25, wrist_R_pitch=-45, grip_R=0.5)
    with_face(st, 'focus')
    return st


def build_ranged_fire():
    dur = 0.3667
    s0 = ranged_aim_state()
    s1 = ranged_aim_state()
    s1.update(hand_L_y=-0.42, hand_L_z=1.37, spine1_pitch=-2, spine2_pitch=-2, head_pitch=-4,
              spine1_yaw=3, pelvis_y=0.012)
    with_face(s1, 'focus', squint_L=0.45, squint_R=0.35)
    s2 = ranged_aim_state()
    s2.update(hand_L_y=-0.47, hand_L_z=1.33, spine1_pitch=5, spine2_pitch=4)
    with_face(s2, 'focus')
    frames = keyclip(dur, [(0.0, s0), (0.07, s0), (0.115, s1), (0.20, s2), (dur, s0)])
    mk = [{'name': 'muzzle_fire', 'time': 0.10, 'frame': 1 + round(0.10 * 30)},
          {'name': 'recoil_peak', 'time': 0.13, 'frame': 1 + round(0.13 * 30)}]
    return frames, mk, 'aim_ready', 'combat_ready'
register('ranged_fire', 0.3667, 'one_shot', 'in_place', 'upper_body', 'aim_ready', 'combat_ready', builder=build_ranged_fire)


def build_ranged_burst():
    dur = 0.6
    aim = ranged_aim_state()
    kick = ranged_aim_state()
    kick.update(hand_L_y=-0.42, hand_L_z=1.375, spine1_pitch=-2, spine2_pitch=-2, head_pitch=-3, pelvis_y=0.01)
    with_face(kick, 'focus', squint_L=0.55, squint_R=0.45, jaw_open=0.12)
    settle = ranged_aim_state()
    settle.update(hand_L_y=-0.465, hand_L_z=1.34, spine1_pitch=4.5, spine2_pitch=3.5)
    with_face(settle, 'focus')
    frames = keyclip(dur, [
        (0.0, aim), (0.07, aim), (0.10, kick), (0.18, settle),
        (0.23, kick), (0.31, settle), (0.39, kick), (0.48, settle), (dur, aim)])
    mk = [{'name': 'muzzle_fire_1', 'time': 0.10, 'frame': 1 + round(0.10 * 30)},
          {'name': 'muzzle_fire_2', 'time': 0.26, 'frame': 1 + round(0.26 * 30)},
          {'name': 'muzzle_fire_3', 'time': 0.42, 'frame': 1 + round(0.42 * 30)}]
    return frames, mk, 'aim_ready', 'combat_ready'
register('ranged_burst', 0.6, 'one_shot', 'in_place', 'upper_body', 'aim_ready', 'combat_ready', builder=build_ranged_burst)


def build_reload():
    dur = 1.8
    base = combat_base()
    # left arm holds the cyber forearm across the chest so the cell is presented
    hold = dict(base); hold['face'] = {}
    hold.update(pelvis_z=-0.065, pelvis_yaw=6, spine1_yaw=0, spine2_yaw=0, spine3_yaw=0, head_yaw=8, head_pitch=10,
                arm_L_mode=1, hand_L_x=0.20, hand_L_y=-0.36, hand_L_z=1.16,
                pole_L_x=0.55, pole_L_y=0.15, pole_L_z=-0.30, wrist_L_pitch=-35, grip_L=0.45,
                hand_R_x=-0.30, hand_R_y=-0.24, hand_R_z=1.05, wrist_R_pitch=-20, grip_R=0.25)
    with_face(hold, 'focus')
    # compute cell slot for this held pose
    slot = cell_center_world(hold)
    # right hand reaches the cell
    reach = dict(hold); reach['face'] = {}
    reach = solve_hand_palm(reach, slot + Vector((-0.005, -0.015, 0.005)), 'R')
    reach.update(grip_R=0.28, head_pitch=12)
    with_face(reach, 'focus')
    grab = dict(reach); grab['face'] = {}
    grab.update(grip_R=0.85)
    # pull cell out and inspect (attached to R hand)
    pull = dict(base); pull['face'] = {}
    pull.update(pelvis_z=-0.055, pelvis_yaw=4, spine1_pitch=3, spine1_yaw=0, spine2_yaw=0, spine3_yaw=0,
                head_pitch=13, head_yaw=6,
                arm_L_mode=1, hand_L_x=0.20, hand_L_y=-0.36, hand_L_z=1.16,
                pole_L_x=0.55, pole_L_y=0.15, pole_L_z=-0.30, wrist_L_pitch=-35, grip_L=0.35,
                arm_R_mode=1, pole_R_x=-0.52, pole_R_y=0.25, pole_R_z=-0.25,
                wrist_R_pitch=-35, grip_R=0.85, cell_attach=1.0)
    pull = solve_hand_palm(pull, Vector((-0.14, -0.40, 1.24)), 'R')
    with_face(pull, 'focus', squint_L=0.35, squint_R=0.35, brow_lower_L=0.4, brow_lower_R=0.4)
    pull_hi = dict(pull); pull_hi['face'] = {}
    pull_hi = solve_hand_palm(pull_hi, Vector((-0.16, -0.41, 1.30)), 'R')
    pull_hi.update(wrist_R_roll=25, wrist_R_pitch=-20, head_pitch=8)
    # insert: bring cell back to slot, still attached
    ret = dict(hold); ret['face'] = {}
    ret = solve_hand_palm(ret, slot + Vector((-0.005, -0.015, 0.005)), 'R')
    ret.update(cell_attach=1.0, grip_R=0.85, head_pitch=11)
    with_face(ret, 'focus')
    inserted = dict(hold); inserted['face'] = {}
    inserted = solve_hand_palm(inserted, slot + Vector((-0.005, -0.015, 0.005)), 'R')
    inserted.update(cell_attach=0.0, grip_R=0.55, head_pitch=9)
    release = dict(hold); release['face'] = {}
    release.update(head_pitch=4, head_yaw=4, grip_R=0.25)
    with_face(release, 'focus')
    with_face(hold, 'focus')
    frames = keyclip(dur, [
        (0.0, hold), (0.22, hold), (0.32, reach), (0.37, grab), (0.42, grab),
        (0.66, pull), (0.86, pull_hi), (1.06, pull), (1.28, ret), (1.34, ret),
        (1.42, inserted), (1.58, release), (dur, base)])
    mk = [{'name': 'reload_handoff_grab', 'time': 0.37, 'frame': 1 + round(0.37 * 30)},
          {'name': 'reload_cell_pull', 'time': 0.45, 'frame': 1 + round(0.45 * 30)},
          {'name': 'reload_handoff_insert', 'time': 1.34, 'frame': 1 + round(1.34 * 30)},
          {'name': 'reload_complete', 'time': 1.72, 'frame': 1 + round(1.72 * 30)}]
    return frames, mk, 'combat_ready', 'combat_ready'
register('reload', 1.8, 'one_shot', 'in_place', 'upper_body', 'combat_ready', 'combat_ready', builder=build_reload)


def build_cast_directional():
    dur = 0.7
    base = combat_base()
    # wind up left arm across chest
    wind = dict(base); wind['face'] = {}
    wind.update(pelvis_z=-0.10, pelvis_yaw=-10, spine1_yaw=-10, spine2_yaw=-8, spine3_yaw=-6,
                spine1_pitch=4, head_yaw=6, head_pitch=0,
                hand_L_x=0.05, hand_L_y=-0.26, hand_L_z=1.30,
                hand_R_x=-0.30, hand_R_y=-0.20, hand_R_z=1.12, grip_L=0.45)
    with_face(wind, 'focus', brow_lower_L=0.6, brow_lower_R=0.6)
    # push left arm forward-left directional cast
    push = dict(base); push['face'] = {}
    push.update(pelvis_z=-0.09, pelvis_y=-0.05, pelvis_yaw=12, spine1_pitch=10, spine1_yaw=10,
                spine2_pitch=7, spine2_yaw=8, spine3_yaw=6, head_yaw=-4, head_pitch=-2,
                hand_L_x=0.28, hand_L_y=-0.51, hand_L_z=1.34,
                pole_L_x=0.45, pole_L_y=0.35, pole_L_z=-0.18, wrist_L_pitch=-5,
                hand_R_x=-0.34, hand_R_y=-0.10, hand_R_z=1.04, grip_L=0.15, grip_R=0.35)
    with_face(push, 'anger', jaw_open=0.2)
    rec = dict(base); rec['face'] = {}
    rec.update(pelvis_y=-0.01, head_pitch=2, hand_L_x=0.24, hand_L_y=-0.42, hand_L_z=1.30)
    with_face(rec, 'focus')
    frames = keyclip(dur, [(0.0, base), (0.18, wind), (0.30, wind), (0.40, push), (0.50, push), (0.62, rec), (dur, base)])
    mk = [{'name': 'cast_windup', 'time': 0.18, 'frame': 1 + round(0.18 * 30)},
          {'name': 'cast_release', 'time': 0.38, 'frame': 1 + round(0.38 * 30)},
          {'name': 'cast_recover', 'time': 0.62, 'frame': 1 + round(0.62 * 30)}]
    return frames, mk, 'combat_ready', 'combat_ready'
register('cast_directional', 0.7, 'one_shot', 'in_place', 'upper_body', 'combat_ready', 'combat_ready', builder=build_cast_directional)


def build_cast_ground():
    dur = 0.9333
    base = combat_base()
    wind = dict(base); wind['face'] = {}
    wind.update(pelvis_z=-0.15, pelvis_pitch=12, spine1_pitch=12, spine2_pitch=8, head_pitch=12,
                hand_L_x=0.20, hand_L_y=-0.34, hand_L_z=1.32, grip_L=0.4)
    with_face(wind, 'focus')
    crouch = dict(base); crouch['face'] = {}
    crouch.update(pelvis_z=-0.30, pelvis_yaw=4, pelvis_pitch=18, spine1_pitch=22, spine2_pitch=16, spine3_pitch=8,
                  neck_pitch=10, head_pitch=14, head_yaw=4,
                  hand_L_x=0.24, hand_L_y=-0.36, hand_L_z=0.46,
                  pole_L_x=0.55, pole_L_y=0.1, pole_L_z=-0.15, wrist_L_pitch=-45,
                  hand_R_x=-0.36, hand_R_y=-0.08, hand_R_z=0.92, wrist_R_pitch=-15, grip_L=0.12, grip_R=0.3,
                  foot_L_x=0.16, foot_L_y=-0.08, foot_L_yaw=16, foot_R_x=-0.17, foot_R_y=0.08, foot_R_yaw=-18,
                  knee_L_x=0.32, knee_R_x=-0.34, knee_L_y=-1.0, knee_R_y=-1.0)
    with_face(crouch, 'focus', brow_lower_L=0.6, brow_lower_R=0.6, jaw_open=0.08)
    release = dict(crouch); release['face'] = {}
    release.update(hand_L_y=-0.40, hand_L_z=0.42, spine1_pitch=24, grip_L=0.05, head_pitch=16)
    with_face(release, 'anger', jaw_open=0.16)
    rise = dict(base); rise['face'] = {}
    rise.update(pelvis_z=-0.16, pelvis_pitch=8, spine1_pitch=10, spine2_pitch=6, head_pitch=4,
                hand_L_x=0.25, hand_L_y=-0.32, hand_L_z=0.95, grip_L=0.3)
    with_face(rise, 'focus')
    frames = keyclip(dur, [(0.0, base), (0.18, wind), (0.36, crouch), (0.48, release), (0.56, release), (0.76, rise), (dur, base)])
    mk = [{'name': 'cast_ground_aim', 'time': 0.16, 'frame': 1 + round(0.16 * 30)},
          {'name': 'cast_ground_release', 'time': 0.46, 'frame': 1 + round(0.46 * 30)},
          {'name': 'cast_ground_recover', 'time': 0.80, 'frame': 1 + round(0.80 * 30)}]
    return frames, mk, 'combat_ready', 'combat_ready'
register('cast_ground', 0.9333, 'one_shot', 'in_place', 'upper_body', 'combat_ready', 'combat_ready', builder=build_cast_ground)


def build_cast_self():
    dur = 0.7
    base = combat_base()
    gather = dict(base); gather['face'] = {}
    gather.update(pelvis_z=-0.13, spine1_pitch=10, spine2_pitch=8, spine3_pitch=4, head_pitch=8,
                  hand_L_x=0.08, hand_L_y=-0.26, hand_L_z=1.22,
                  hand_R_x=-0.08, hand_R_y=-0.26, hand_R_z=1.22,
                  pole_L_x=0.55, pole_L_y=0.25, pole_L_z=-0.25,
                  pole_R_x=-0.55, pole_R_y=0.25, pole_R_z=-0.25,
                  wrist_L_pitch=-40, wrist_R_pitch=-40, grip_L=0.6, grip_R=0.6)
    with_face(gather, 'focus')
    burst = dict(base); burst['face'] = {}
    burst.update(pelvis_z=-0.06, pelvis_pitch=0, spine1_pitch=-4, spine2_pitch=-4, spine3_pitch=-2, head_pitch=-6,
                 arm_L_mode=1, hand_L_x=0.50, hand_L_y=-0.18, hand_L_z=1.06,
                 pole_L_x=0.55, pole_L_y=0.35, pole_L_z=-0.20,
                 arm_R_mode=1, hand_R_x=-0.50, hand_R_y=-0.18, hand_R_z=1.06,
                 pole_R_x=-0.55, pole_R_y=0.35, pole_R_z=-0.20,
                 wrist_L_pitch=10, wrist_R_pitch=10, grip_L=0.05, grip_R=0.05)
    with_face(burst, 'anger', jaw_open=0.18, brow_raise_L=0.3, brow_raise_R=0.3)
    settle = dict(base); settle['face'] = {}
    settle.update(pelvis_z=-0.06, hand_L_x=0.40, hand_L_y=-0.16, hand_L_z=1.06,
                  hand_R_x=-0.40, hand_R_y=-0.16, hand_R_z=1.06, grip_L=0.2, grip_R=0.2)
    with_face(settle, 'focus')
    frames = keyclip(dur, [(0.0, base), (0.16, gather), (0.30, gather), (0.38, burst), (0.50, burst), (0.62, settle), (dur, base)])
    mk = [{'name': 'cast_self_charge', 'time': 0.16, 'frame': 1 + round(0.16 * 30)},
          {'name': 'cast_self_release', 'time': 0.36, 'frame': 1 + round(0.36 * 30)}]
    return frames, mk, 'combat_ready', 'combat_ready'
register('cast_self', 0.7, 'one_shot', 'in_place', 'base', 'combat_ready', 'combat_ready', builder=build_cast_self)


def channel_pose():
    st = combat_base()
    st.update(pelvis_z=-0.09, pelvis_yaw=10, spine1_pitch=8, spine1_yaw=2, spine2_pitch=5,
              head_pitch=0, head_yaw=2,
              hand_L_x=0.20, hand_L_y=-0.50, hand_L_z=1.34,
              pole_L_x=0.46, pole_L_y=0.4, pole_L_z=-0.18, wrist_L_pitch=-4, grip_L=0.35)
    # right hand supports left forearm
    st = solve_hand_palm(st, Vector((0.205, -0.40, 1.30)), 'R')
    st.update(wrist_R_roll=-20, grip_R=0.45)
    with_face(st, 'focus', brow_lower_L=0.5, brow_lower_R=0.5, squint_L=0.25, squint_R=0.25)
    return st


def build_channel_start():
    dur = 0.5
    base = combat_base()
    mid = dict(base); mid['face'] = {}
    mid.update(pelvis_z=-0.07, spine1_pitch=5, hand_L_x=0.22, hand_L_y=-0.42, hand_L_z=1.30, grip_L=0.4)
    with_face(mid, 'focus')
    ch = channel_pose()
    frames = keyclip(dur, [(0.0, base), (0.24, mid), (0.40, ch), (dur, ch)])
    mk = [{'name': 'channel_enter', 'time': 0.24, 'frame': 1 + round(0.24 * 30)},
          {'name': 'channel_loop_ready', 'time': 0.5, 'frame': len(frames)}]
    return frames, mk, 'combat_ready', 'channel_hold'
register('channel_start', 0.5, 'one_shot', 'in_place', 'upper_body', 'combat_ready', 'channel_hold', builder=build_channel_start)


def build_channel_loop():
    dur = 1.2
    ch = channel_pose()
    def fn(t, u):
        w = 2 * math.pi * u
        st = dict(ch); st['face'] = dict(ch.get('face', {}))
        st['hand_L_y'] = ch['hand_L_y'] + 0.008 * math.sin(w * 2)
        st['hand_L_z'] = ch['hand_L_z'] + 0.006 * math.sin(w * 2 + 0.7)
        st['hand_L_x'] = ch['hand_L_x'] + 0.004 * math.sin(w * 3)
        st['spine1_pitch'] = ch['spine1_pitch'] + 1.0 * math.sin(w * 2)
        st['pelvis_z'] = ch['pelvis_z'] + 0.004 * math.sin(w * 2)
        st['head_pitch'] = 0.8 * math.sin(w * 2)
        st['wrist_L_pitch'] = ch['wrist_L_pitch'] + 1.2 * math.sin(w * 3)
        st['grip_L'] = 0.35 + 0.06 * math.sin(w * 2)
        st['hair1_pitch'] = -2.0 + 2.0 * math.sin(w * 2)
        st['hair2_pitch'] = -3.0 * math.sin(w * 2 - 0.5)
        return st
    frames = sample_proc(dur, fn)
    frames[-1] = (frames[-1][0], frames[0][1])
    mk = [{'name': 'channel_emit', 'time': 0.0, 'frame': 1},
          {'name': 'channel_emit_tick', 'time': 0.6, 'frame': 1 + round(0.6 * 30)}]
    return frames, mk, 'channel_hold', 'channel_hold'
register('channel_loop', 1.2, 'loop', 'in_place', 'upper_body', 'channel_hold', 'channel_hold', builder=build_channel_loop)


def build_channel_end():
    dur = 0.5
    ch = channel_pose()
    low = dict(ch); low['face'] = {}
    low.update(pelvis_z=-0.07, spine1_pitch=4, hand_L_x=0.24, hand_L_y=-0.38, hand_L_z=1.20,
               hand_R_x=-0.28, hand_R_y=-0.24, hand_R_z=1.05, grip_L=0.35, grip_R=0.3)
    with_face(low, 'focus')
    end = dict(combat_base()); end['face'] = {}
    end.update(pelvis_z=-0.06, hand_L_x=0.24, hand_L_y=-0.30, hand_L_z=1.08, head_pitch=2)
    with_face(end, 'focus')
    frames = keyclip(dur, [(0.0, ch), (0.18, low), (0.36, end), (dur, end)])
    mk = [{'name': 'channel_release_complete', 'time': 0.28, 'frame': 1 + round(0.28 * 30)},
          {'name': 'channel_end', 'time': 0.5, 'frame': len(frames)}]
    return frames, mk, 'channel_hold', 'combat_ready'
register('channel_end', 0.5, 'one_shot', 'in_place', 'upper_body', 'channel_hold', 'combat_ready', builder=build_channel_end)


def build_channel_interrupt():
    dur = 0.4
    ch = channel_pose()
    recoil = dict(ch); recoil['face'] = {}
    recoil.update(pelvis_z=-0.12, pelvis_y=0.04, pelvis_yaw=-8, spine1_pitch=-5, spine1_roll=-6,
                  spine2_pitch=-4, spine2_roll=-5, spine3_roll=-3,
                  neck_pitch=6, head_pitch=-10, head_yaw=14, head_roll=-6,
                  hand_L_x=0.34, hand_L_y=-0.22, hand_L_z=1.48,
                  pole_L_x=0.55, pole_L_y=0.30, pole_L_z=-0.30, wrist_L_pitch=-50,
                  hand_R_x=-0.12, hand_R_y=-0.30, hand_R_z=1.16,
                  pole_R_x=-0.50, pole_R_y=0.30, pole_R_z=-0.20, wrist_R_pitch=-60,
                  grip_L=0.75, grip_R=0.75)
    with_face(recoil, 'pain', squint_L=0.8, squint_R=0.8, jaw_open=0.28, brow_lower_L=0.8, brow_lower_R=0.8)
    settle = dict(ch); settle['face'] = {}
    settle.update(pelvis_z=-0.11, pelvis_y=0.015, pelvis_yaw=-4,
                  spine1_pitch=4, spine2_pitch=2, head_yaw=4, head_pitch=2,
                  hand_L_x=0.30, hand_L_y=-0.26, hand_L_z=1.26, grip_L=0.6,
                  hand_R_x=-0.24, hand_R_y=-0.25, hand_R_z=1.12, grip_R=0.5)
    with_face(settle, 'pain', squint_L=0.5, squint_R=0.4)
    frames = keyclip(dur, [(0.0, ch), (0.09, recoil), (0.22, recoil), (dur, settle)])
    mk = [{'name': 'channel_interrupted', 'time': 0.05, 'frame': 1 + round(0.05 * 30)},
          {'name': 'channel_interrupt_recover', 'time': 0.3, 'frame': 1 + round(0.3 * 30)}]
    return frames, mk, 'channel_hold', 'guard_recovering'
register('channel_interrupt', 0.4, 'one_shot', 'in_place', 'upper_body', 'channel_hold', 'guard_recovering', builder=build_channel_interrupt)


def charge_pose():
    st = combat_base()
    st.update(pelvis_z=-0.14, pelvis_y=0.04, pelvis_yaw=-16, pelvis_pitch=6,
              spine1_pitch=8, spine1_yaw=-10, spine2_pitch=6, spine2_yaw=-8, spine3_pitch=3, spine3_yaw=-6,
              head_yaw=12, head_pitch=2,
              arm_L_mode=1, hand_L_x=0.30, hand_L_y=-0.06, hand_L_z=1.00,
              pole_L_x=0.55, pole_L_y=0.35, pole_L_z=-0.25, wrist_L_pitch=-30,
              arm_R_mode=1, hand_R_x=-0.28, hand_R_y=-0.36, hand_R_z=1.22,
              pole_R_x=-0.55, pole_R_y=0.30, pole_R_z=-0.20, wrist_R_pitch=-40,
              grip_L=0.85, grip_R=0.65)
    with_face(st, 'anger', brow_lower_L=0.8, brow_lower_R=0.8, jaw_open=0.08)
    return st


def build_charge_start():
    dur = 0.6667
    base = combat_base()
    coil = dict(charge_pose()); coil['face'] = {}
    coil.update(pelvis_z=-0.18, pelvis_y=0.05, hand_L_y=-0.02, hand_L_z=0.96)
    with_face(coil, 'anger', brow_lower_L=0.9, brow_lower_R=0.9, jaw_open=0.12)
    hold = charge_pose()
    frames = keyclip(dur, [(0.0, base), (0.28, coil), (0.48, hold), (dur, hold)])
    mk = [{'name': 'charge_begin', 'time': 0.1, 'frame': 1 + round(0.1 * 30)},
          {'name': 'charge_ready', 'time': 0.56, 'frame': len(frames)}]
    return frames, mk, 'combat_ready', 'charge_hold'
register('charge_start', 0.6667, 'one_shot', 'in_place', 'upper_body', 'combat_ready', 'charge_hold', builder=build_charge_start)


def build_charge_hold():
    dur = 1.0
    ch = charge_pose()
    def fn(t, u):
        w = 2 * math.pi * u
        tremble = math.sin(w * 6)
        st = dict(ch); st['face'] = dict(ch.get('face', {}))
        st['pelvis_z'] = ch['pelvis_z'] + 0.006 * math.sin(w * 2)
        st['spine1_pitch'] = ch['spine1_pitch'] + 1.5 * math.sin(w * 2)
        st['spine2_roll'] = 1.2 * tremble
        st['hand_L_x'] = ch['hand_L_x'] + 0.006 * tremble
        st['hand_L_y'] = ch['hand_L_y'] + 0.006 * math.sin(w * 2 + 0.5)
        st['hand_L_z'] = ch['hand_L_z'] + 0.005 * math.sin(w * 3)
        st['hand_R_z'] = ch['hand_R_z'] + 0.005 * math.sin(w * 2 + 1.0)
        st['grip_L'] = 0.85 + 0.06 * tremble
        st['head_pitch'] = ch['head_pitch'] + 1.0 * math.sin(w * 2)
        st['hair1_pitch'] = -3.0 + 2.0 * math.sin(w * 2)
        st['hair2_pitch'] = -2.5 * math.sin(w * 2 - 0.6)
        return st
    frames = sample_proc(dur, fn)
    frames[-1] = (frames[-1][0], frames[0][1])
    mk = [{'name': 'charge_hold_tick', 'time': 0.0, 'frame': 1},
          {'name': 'charge_hold_tick', 'time': 0.5, 'frame': 1 + round(0.5 * 30)}]
    return frames, mk, 'charge_hold', 'charge_hold'
register('charge_hold', 1.0, 'loop', 'in_place', 'upper_body', 'charge_hold', 'charge_hold', builder=build_charge_hold)


def build_charge_release():
    dur = 0.6667
    ch = charge_pose()
    # thrust left arm forward, weight transfer
    thrust = dict(ch); thrust['face'] = {}
    thrust.update(pelvis_z=-0.12, pelvis_y=-0.10, pelvis_yaw=14, pelvis_pitch=10,
                  spine1_pitch=18, spine1_yaw=12, spine2_pitch=12, spine2_yaw=10, spine3_pitch=6, spine3_yaw=6,
                  neck_pitch=-4, head_pitch=-4, head_yaw=-4,
                  hand_L_x=0.10, hand_L_y=-0.52, hand_L_z=1.38,
                  pole_L_x=0.46, pole_L_y=0.35, pole_L_z=-0.20, wrist_L_pitch=-5,
                  hand_R_x=-0.36, hand_R_y=0.06, hand_R_z=1.00,
                  pole_R_x=-0.55, pole_R_y=0.35, pole_R_z=-0.25, wrist_R_pitch=-10,
                  grip_L=0.15, grip_R=0.35,
                  foot_R_y=0.13, foot_R_pitch=10, foot_R_z=0.118, toe_R_pitch=-10)
    with_face(thrust, 'anger', jaw_open=0.3, brow_lower_L=1, brow_lower_R=1)
    follow = dict(thrust); follow['face'] = {}
    follow.update(pelvis_y=-0.12, spine1_pitch=20, hand_L_y=-0.54, hand_L_z=1.34, grip_L=0.1)
    with_face(follow, 'anger', jaw_open=0.2)
    rec = dict(combat_base()); rec['face'] = {}
    rec.update(pelvis_y=-0.03, spine1_pitch=8, hand_L_x=0.22, hand_L_y=-0.40, hand_L_z=1.26)
    with_face(rec, 'focus')
    frames = keyclip(dur, [(0.0, ch), (0.14, thrust), (0.24, follow), (0.40, follow), (dur, rec)])
    mk = [{'name': 'charge_release_fire', 'time': 0.14, 'frame': 1 + round(0.14 * 30)},
          {'name': 'charge_weight_transfer', 'time': 0.24, 'frame': 1 + round(0.24 * 30)},
          {'name': 'charge_release_recover', 'time': 0.46, 'frame': 1 + round(0.46 * 30)}]
    return frames, mk, 'charge_hold', 'combat_ready'
register('charge_release', 0.6667, 'one_shot', 'in_place', 'upper_body', 'charge_hold', 'combat_ready', builder=build_charge_release)


def build_charge_cancel():
    dur = 0.5
    ch = charge_pose()
    drop = dict(ch); drop['face'] = {}
    drop.update(pelvis_z=-0.10, pelvis_y=0.02, pelvis_yaw=-6, spine1_pitch=6, spine1_yaw=-2,
                spine2_pitch=4, spine2_yaw=-2, head_yaw=4, head_pitch=4,
                hand_L_x=0.30, hand_L_y=-0.14, hand_L_z=0.98, grip_L=0.55,
                hand_R_x=-0.28, hand_R_y=-0.24, hand_R_z=1.10, grip_R=0.35)
    with_face(drop, 'concern_sadness', jaw_open=0.16)
    base = combat_base()
    end = dict(base); end['face'] = {}
    end.update(pelvis_z=-0.055, spine1_pitch=2, head_pitch=2, hand_L_x=0.26, hand_L_y=-0.30, hand_L_z=1.06,
               grip_L=0.35, grip_R=0.35)
    with_face(end, 'focus')
    frames = keyclip(dur, [(0.0, ch), (0.18, drop), (0.34, drop), (dur, end)])
    mk = [{'name': 'charge_canceled', 'time': 0.12, 'frame': 1 + round(0.12 * 30)},
          {'name': 'charge_cancel_safe', 'time': 0.5, 'frame': len(frames)}]
    return frames, mk, 'charge_hold', 'combat_ready'
register('charge_cancel', 0.5, 'one_shot', 'in_place', 'upper_body', 'charge_hold', 'combat_ready', builder=build_charge_cancel)


def build_deploy():
    dur = 1.3333
    base = combat_base()
    # reach to beacon at hip (right hand)
    beacon_rest = Vector((0.185, 0.095, 1.01))
    reach = dict(base); reach['face'] = {}
    reach.update(pelvis_z=-0.07, pelvis_yaw=4, head_yaw=18, head_pitch=12,
                 hand_L_x=0.25, hand_L_y=-0.30, hand_L_z=1.10,
                 hand_R_x=-0.30, hand_R_y=-0.10, hand_R_z=1.02, grip_R=0.25)
    reach = solve_hand_palm(reach, beacon_rest, 'R')
    with_face(reach, 'focus', brow_lower_L=0.4, brow_lower_R=0.4)
    grab = dict(reach); grab['face'] = {}
    grab.update(grip_R=0.78, beacon_mode='hand_R')
    with_face(grab, 'focus')
    # crouch and place beacon on the ground in front
    place = dict(base); place['face'] = {}
    place.update(pelvis_z=-0.30, pelvis_y=-0.02, pelvis_pitch=14, pelvis_yaw=4,
                 spine1_pitch=18, spine2_pitch=12, spine3_pitch=6, neck_pitch=10, head_pitch=14, head_yaw=4,
                 hand_L_x=0.28, hand_L_y=-0.24, hand_L_z=1.00,
                 arm_R_mode=1, pole_R_x=-0.55, pole_R_y=0.15, pole_R_z=-0.20,
                 wrist_R_pitch=-45, grip_R=0.78, beacon_mode='hand_R',
                 foot_L_x=0.17, foot_L_y=-0.06, foot_L_yaw=14, foot_R_x=-0.18, foot_R_y=0.08, foot_R_yaw=-18,
                 knee_L_x=0.32, knee_R_x=-0.34, knee_L_y=-1.0, knee_R_y=-1.0)
    # palm target near beacon top (ground beacon origin z=0; center body z~0.06)
    place = solve_hand_palm(place, Vector((0.18, -0.40, 0.09)), 'R')
    with_face(place, 'focus', jaw_open=0.08)
    ground = dict(place); ground['face'] = {}
    ground.update(beacon_mode='ground', beacon_gx=0.18, beacon_gy=-0.42, beacon_gz=0.0, beacon_gyaw=0.0,
                  grip_R=0.72)
    release = dict(ground); release['face'] = {}
    release.update(beacon_mode='ground', beacon_gx=0.18, beacon_gy=-0.42, beacon_gz=0.0, beacon_gyaw=0.0,
                   grip_R=0.15)
    # hand lifts from ground
    lift = dict(release); lift['face'] = {}
    lift.update(pelvis_z=-0.20, pelvis_pitch=8, spine1_pitch=10, spine2_pitch=6, head_pitch=6,
                hand_R_x=-0.26, hand_R_y=-0.24, hand_R_z=0.72, wrist_R_pitch=-25, grip_R=0.2)
    with_face(lift, 'focus')
    end = dict(base); end['face'] = {}
    end.update(beacon_mode='ground', beacon_gx=0.18, beacon_gy=-0.42, beacon_gz=0.0, beacon_gyaw=0.0,
               head_yaw=6, head_pitch=4)
    with_face(end, 'focus')
    frames = keyclip(dur, [
        (0.0, base), (0.18, reach), (0.25, reach), (0.30, grab), (0.58, place), (0.66, ground),
        (0.76, release), (0.90, lift), (1.10, end), (dur, end)])
    mk = [{'name': 'deploy_grab', 'time': 0.30, 'frame': 1 + round(0.30 * 30)},
          {'name': 'deploy_attach_release', 'time': 0.66, 'frame': 1 + round(0.66 * 30)},
          {'name': 'deploy_placed', 'time': 0.76, 'frame': 1 + round(0.76 * 30)},
          {'name': 'deploy_complete', 'time': 1.1, 'frame': 1 + round(1.1 * 30)}]
    return frames, mk, 'combat_ready', 'combat_ready_with_beacon'
register('deploy', 1.3333, 'one_shot', 'in_place', 'upper_body', 'combat_ready', 'combat_ready_with_beacon', builder=build_deploy)


def uplink_pose():
    st = combat_base()
    st.update(pelvis_z=-0.06, pelvis_yaw=6, pelvis_pitch=6, spine1_pitch=6, spine1_yaw=2,
              spine2_pitch=4, head_pitch=10, head_yaw=2, eye_pitch=8,
              arm_L_mode=1, hand_L_x=0.20, hand_L_y=-0.40, hand_L_z=1.36,
              pole_L_x=0.52, pole_L_y=0.35, pole_L_z=-0.20, wrist_L_pitch=-15, grip_L=0.25,
              arm_R_mode=1, hand_R_x=0.02, hand_R_y=-0.36, hand_R_z=1.26,
              pole_R_x=-0.50, pole_R_y=0.30, pole_R_z=-0.22, wrist_R_pitch=-35, grip_R=0.35)
    with_face(st, 'focus')
    return st


def build_uplink_start():
    dur = 0.6
    base = combat_base()
    mid = dict(base); mid['face'] = {}
    mid.update(pelvis_z=-0.06, spine1_pitch=4, head_pitch=6,
               hand_L_x=0.22, hand_L_y=-0.34, hand_L_z=1.25, hand_R_x=-0.15, hand_R_y=-0.32, hand_R_z=1.15)
    with_face(mid, 'focus')
    up = uplink_pose()
    frames = keyclip(dur, [(0.0, base), (0.28, mid), (0.45, up), (dur, up)])
    mk = [{'name': 'uplink_begin', 'time': 0.28, 'frame': 1 + round(0.28 * 30)},
          {'name': 'uplink_ready', 'time': 0.5, 'frame': len(frames)}]
    return frames, mk, 'combat_ready', 'uplink_hold'
register('uplink_start', 0.6, 'one_shot', 'in_place', 'upper_body', 'combat_ready', 'uplink_hold', builder=build_uplink_start)


def build_uplink_loop():
    dur = 1.5
    up = uplink_pose()
    def fn(t, u):
        w = 2 * math.pi * u
        st = dict(up); st['face'] = dict(up.get('face', {}))
        st['hand_R_x'] = up['hand_R_x'] + 0.022 * math.sin(w * 4)
        st['hand_R_y'] = up['hand_R_y'] + 0.012 * math.sin(w * 4 + 0.8)
        st['hand_R_z'] = up['hand_R_z'] + 0.012 * math.sin(w * 6)
        # individual finger taps
        st['curl_index_R'] = 0.25 + 0.25 * (math.sin(w * 4) > 0)
        st['curl_middle_R'] = 0.25 + 0.25 * (math.sin(w * 4 + 1.5) > 0)
        st['curl_ring_R'] = 0.25 + 0.20 * (math.sin(w * 4 + 2.5) > 0)
        st['spread_R'] = 0.15 + 0.05 * math.sin(w * 2)
        st['hand_L_z'] = up['hand_L_z'] + 0.006 * math.sin(w * 2)
        st['spine1_pitch'] = up['spine1_pitch'] + 0.8 * math.sin(w * 2)
        st['head_pitch'] = up['head_pitch'] + 1.5 * math.sin(w * 2)
        st['head_yaw'] = up['head_yaw'] + 3.0 * math.sin(w)
        st['eye_yaw'] = 5.0 * math.sin(w)
        st['pelvis_z'] = up['pelvis_z'] + 0.004 * math.sin(w * 2)
        st['hair1_pitch'] = -2.0 + 2.0 * math.sin(w * 2)
        st['hair2_pitch'] = -2.0 * math.sin(w * 2 - 0.5)
        return st
    frames = sample_proc(dur, fn)
    frames[-1] = (frames[-1][0], frames[0][1])
    mk = [{'name': 'uplink_pulse', 'time': 0.0, 'frame': 1},
          {'name': 'uplink_pulse', 'time': 0.75, 'frame': 1 + round(0.75 * 30)}]
    return frames, mk, 'uplink_hold', 'uplink_hold'
register('uplink_loop', 1.5, 'loop', 'in_place', 'upper_body', 'uplink_hold', 'uplink_hold', builder=build_uplink_loop)


def build_uplink_end():
    dur = 0.5
    up = uplink_pose()
    confirm = dict(up); confirm['face'] = {}
    confirm.update(pelvis_z=-0.04, spine1_pitch=3, head_pitch=4, head_yaw=0,
                   hand_L_x=0.20, hand_L_y=-0.42, hand_L_z=1.38, grip_L=0.1,
                   hand_R_x=0.03, hand_R_y=-0.34, hand_R_z=1.30, wrist_R_pitch=-25, grip_R=0.65)
    with_face(confirm, 'joy_confidence', mouth_smile_L=0.45, mouth_smile_R=0.45)
    nod = dict(confirm); nod['face'] = dict(confirm.get('face', {}))
    nod.update(head_pitch=10, neck_pitch=5, hand_R_z=1.24)
    base = combat_base()
    end = dict(base); end['face'] = {}
    end.update(head_pitch=1, hand_L_x=0.24, hand_L_y=-0.32, hand_L_z=1.16)
    with_face(end, 'focus')
    frames = keyclip(dur, [(0.0, up), (0.18, confirm), (0.28, nod), (0.40, end), (dur, end)])
    mk = [{'name': 'uplink_complete', 'time': 0.22, 'frame': 1 + round(0.22 * 30)},
          {'name': 'uplink_end', 'time': 0.5, 'frame': len(frames)}]
    return frames, mk, 'uplink_hold', 'combat_ready'
register('uplink_end', 0.5, 'one_shot', 'in_place', 'upper_body', 'uplink_hold', 'combat_ready', builder=build_uplink_end)


def build_uplink_cancel():
    dur = 0.4667
    up = uplink_pose()
    recoil = dict(up); recoil['face'] = {}
    recoil.update(pelvis_z=-0.09, pelvis_y=0.03, pelvis_yaw=-6, spine1_pitch=-2, spine1_yaw=-4,
                  head_pitch=-2, head_yaw=16, head_roll=4,
                  hand_L_x=0.30, hand_L_y=-0.20, hand_L_z=1.20, grip_L=0.45,
                  hand_R_x=-0.28, hand_R_y=-0.14, hand_R_z=1.00, grip_R=0.35)
    with_face(recoil, 'surprise', brow_raise_L=0.7, brow_raise_R=0.7, jaw_open=0.18)
    base = combat_base()
    end = dict(base); end['face'] = {}
    end.update(pelvis_z=-0.06, head_yaw=4, hand_L_x=0.24, hand_L_y=-0.30, hand_L_z=1.12)
    with_face(end, 'focus')
    frames = keyclip(dur, [(0.0, up), (0.10, recoil), (0.26, recoil), (dur, end)])
    mk = [{'name': 'uplink_canceled', 'time': 0.06, 'frame': 1 + round(0.06 * 30)},
          {'name': 'uplink_cancel_recover', 'time': 0.3, 'frame': 1 + round(0.3 * 30)}]
    return frames, mk, 'uplink_hold', 'combat_ready'
register('uplink_cancel', 0.4667, 'one_shot', 'in_place', 'upper_body', 'uplink_hold', 'combat_ready', builder=build_uplink_cancel)

# ----------------------------------------------------------------------------
# Hit reactions, stuns, knockdowns, death, sleep, respawn
# ----------------------------------------------------------------------------
def rest_state():
    return make_state()


def build_hit(direction):
    dur = 0.3
    zero = rest_state()
    zero['face'] = {}
    peak = rest_state()
    face_p = {'pain': {}}
    if direction == 'f':
        peak.update(pelvis_y=0.028, pelvis_pitch=-4, spine1_pitch=-11, spine2_pitch=-9, spine3_pitch=-5,
                    neck_pitch=-6, head_pitch=-14, head_yaw=3,
                    arm_L_fwd=24, arm_R_fwd=20, arm_L_out=18, arm_R_out=16,
                    elbow_L_bend=52, elbow_R_bend=48, grip_L=0.45, grip_R=0.45, clav_L_up=4, clav_R_up=4)
        face_p = {'pain': {'squint_L': 0.6, 'squint_R': 0.6, 'jaw_open': 0.18, 'brow_lower_L': 0.5, 'brow_lower_R': 0.5}}
    elif direction == 'b':
        peak.update(pelvis_y=-0.025, pelvis_pitch=5, spine1_pitch=12, spine2_pitch=10, spine3_pitch=6,
                    neck_pitch=4, head_pitch=12, head_yaw=-2,
                    arm_L_fwd=-22, arm_R_fwd=-18, arm_L_out=22, arm_R_out=20,
                    elbow_L_bend=28, elbow_R_bend=24, grip_L=0.35, grip_R=0.35)
        face_p = {'pain': {'squint_L': 0.4, 'squint_R': 0.4, 'jaw_open': 0.12, 'brow_lower_L': 0.4, 'brow_lower_R': 0.4}}
    elif direction == 'l':
        peak.update(pelvis_x=-0.032, pelvis_roll=-4, spine1_roll=-12, spine2_roll=-10, spine3_roll=-5,
                    spine1_yaw=-4, neck_roll=-5, head_roll=-12, head_yaw=-10, head_pitch=3,
                    arm_L_fwd=12, arm_L_out=30, elbow_L_bend=45, arm_R_fwd=6, arm_R_out=18, elbow_R_bend=30,
                    grip_L=0.4, grip_R=0.4)
        face_p = {'pain': {'squint_L': 0.7, 'squint_R': 0.35, 'jaw_open': 0.14}}
    else:
        peak.update(pelvis_x=0.032, pelvis_roll=4, spine1_roll=12, spine2_roll=10, spine3_roll=5,
                    spine1_yaw=4, neck_roll=5, head_roll=12, head_yaw=10, head_pitch=3,
                    arm_R_fwd=12, arm_R_out=30, elbow_R_bend=45, arm_L_fwd=6, arm_L_out=18, elbow_L_bend=30,
                    grip_L=0.4, grip_R=0.4)
        face_p = {'pain': {'squint_R': 0.7, 'squint_L': 0.35, 'jaw_open': 0.14}}
    with_face(peak, **face_p.get('pain', {}))
    settle = blend_states(zero, peak, 0.35)
    settle['face'] = dict(peak.get('face', {}))
    frames = keyclip(dur, [(0.0, zero), (0.10, peak), (0.18, peak), (0.26, settle), (dur, zero)])
    markers = [{'name': f'hit_{direction}_impact', 'time': 0.07, 'frame': 1 + round(0.07 * 30)},
               {'name': f'hit_{direction}_recover', 'time': 0.24, 'frame': 1 + round(0.24 * 30)}]
    return frames, markers, 'additive_rest', 'additive_rest'
for d in ('f', 'b', 'l', 'r'):
    register(f'hit_{d}', 0.3, 'additive', 'in_place', 'additive', 'additive_rest', 'additive_rest', builder=lambda d=d: build_hit(d))


def stun_pose():
    st = make_state(pelvis_z=-0.13, pelvis_pitch=7, pelvis_roll=4, pelvis_yaw=6,
                    spine1_pitch=10, spine1_roll=6, spine1_yaw=-4,
                    spine2_pitch=8, spine2_roll=5, spine2_yaw=-3,
                    spine3_pitch=4, spine3_roll=3,
                    neck_pitch=10, neck_roll=-8, head_pitch=12, head_yaw=-12, head_roll=10,
                    foot_L_x=0.16, foot_L_y=-0.02, foot_L_yaw=14,
                    foot_R_x=-0.17, foot_R_y=0.05, foot_R_yaw=-16,
                    knee_L_x=0.3, knee_R_x=-0.32,
                    arm_L_mode=1, hand_L_x=0.34, hand_L_y=-0.10, hand_L_z=0.92,
                    pole_L_x=0.40, pole_L_y=0.20, pole_L_z=-0.30, wrist_L_pitch=-15,
                    arm_R_mode=1, hand_R_x=-0.32, hand_R_y=-0.06, hand_R_z=0.88,
                    pole_R_x=-0.40, pole_R_y=0.20, pole_R_z=-0.30, wrist_R_pitch=-10,
                    grip_L=0.15, grip_R=0.15)
    with_face(st, 'focus', squint_L=0.55, squint_R=0.45, brow_raise_L=0.2, brow_raise_R=0.2, jaw_open=0.12,
              mouth_frown_L=0.3, mouth_frown_R=0.3)
    return st


def build_stun_start():
    dur = 0.7
    base = combat_base()
    hit = dict(base); hit['face'] = {}
    hit.update(pelvis_z=-0.10, pelvis_x=-0.02, pelvis_roll=-5, spine1_roll=-8, spine2_roll=-6,
               head_roll=-10, head_yaw=14, head_pitch=-4,
               hand_L_x=0.30, hand_L_y=-0.24, hand_L_z=1.20,
               hand_R_x=-0.34, hand_R_y=-0.18, hand_R_z=1.02)
    with_face(hit, 'surprise', jaw_open=0.25, brow_raise_L=0.8, brow_raise_R=0.8, squint_L=0.4, squint_R=0.4)
    wobble = dict(hit); wobble['face'] = {}
    wobble.update(pelvis_x=0.02, pelvis_roll=7, spine1_roll=9, spine2_roll=6,
                  head_roll=12, head_yaw=-10, head_pitch=8,
                  hand_L_x=0.38, hand_L_y=-0.12, hand_L_z=1.00, hand_R_x=-0.34, hand_R_y=-0.05, hand_R_z=0.94)
    with_face(wobble, 'focus', squint_L=0.6, squint_R=0.5, jaw_open=0.15)
    stun = stun_pose()
    frames = keyclip(dur, [(0.0, base), (0.14, hit), (0.36, wobble), (0.55, stun), (dur, stun)])
    mk = [{'name': 'stun_hit', 'time': 0.14, 'frame': 1 + round(0.14 * 30)},
          {'name': 'stun_enter', 'time': 0.55, 'frame': 1 + round(0.55 * 30)}]
    return frames, mk, 'combat_ready', 'stun_hold'
register('stun_start', 0.7, 'one_shot', 'in_place', 'base', 'combat_ready', 'stun_hold', builder=build_stun_start)


def build_stun_loop():
    dur = 1.2
    sp = stun_pose()
    def fn(t, u):
        w = 2 * math.pi * u
        st = dict(sp); st['face'] = dict(sp.get('face', {}))
        st['pelvis_x'] = sp['pelvis_x'] + 0.035 * math.sin(w)
        st['pelvis_y'] = sp['pelvis_y'] + 0.020 * math.cos(w)
        st['pelvis_roll'] = sp['pelvis_roll'] + 4.0 * math.sin(w)
        st['pelvis_yaw'] = sp['pelvis_yaw'] + 3.0 * math.cos(w)
        st['spine1_roll'] = sp['spine1_roll'] + 4.0 * math.sin(w + 0.5)
        st['spine2_pitch'] = sp['spine2_pitch'] + 2.0 * math.sin(w * 2)
        st['head_roll'] = sp['head_roll'] + 10.0 * math.sin(w + 0.8)
        st['head_yaw'] = sp['head_yaw'] + 12.0 * math.sin(w - 0.4)
        st['head_pitch'] = sp['head_pitch'] + 5.0 * math.sin(w * 2 + 0.4)
        st['hand_L_x'] = sp['hand_L_x'] + 0.03 * math.sin(w + 1.0)
        st['hand_L_y'] = sp['hand_L_y'] + 0.03 * math.cos(w)
        st['hand_R_x'] = sp['hand_R_x'] + 0.025 * math.sin(w + 1.8)
        st['hand_R_y'] = sp['hand_R_y'] + 0.025 * math.cos(w + 0.8)
        st['grip_L'] = 0.12 + 0.08 * math.sin(w * 2)
        st['hair1_pitch'] = -2.0 + 4.0 * math.sin(w + 0.5)
        st['hair1_roll'] = 5.0 * math.sin(w + 0.2)
        st['hair2_pitch'] = 4.0 * math.sin(w * 2 - 0.4)
        return st
    frames = sample_proc(dur, fn)
    frames[-1] = (frames[-1][0], frames[0][1])
    mk = [{'name': 'stun_sway', 'time': 0.0, 'frame': 1},
          {'name': 'stun_sway', 'time': 0.6, 'frame': 1 + round(0.6 * 30)}]
    return frames, mk, 'stun_hold', 'stun_hold'
register('stun_loop', 1.2, 'loop', 'in_place', 'base', 'stun_hold', 'stun_hold', builder=build_stun_loop)


def build_stun_end():
    dur = 0.8
    sp = stun_pose()
    shake1 = dict(sp); shake1['face'] = {}
    shake1.update(pelvis_z=-0.08, pelvis_x=0.01, pelvis_roll=0, spine1_pitch=4, spine1_roll=0,
                  spine2_pitch=3, spine2_roll=0, head_yaw=18, head_roll=4, head_pitch=4,
                  hand_L_x=0.31, hand_L_y=-0.12, hand_L_z=0.98,
                  hand_R_x=-0.30, hand_R_y=-0.08, hand_R_z=0.94)
    with_face(shake1, 'focus', squint_L=0.5, squint_R=0.5)
    shake2 = dict(shake1); shake2['face'] = dict(shake1.get('face', {}))
    shake2.update(head_yaw=-14, head_roll=-3)
    shake3 = dict(shake1); shake3['face'] = dict(shake1.get('face', {}))
    shake3.update(head_yaw=4, head_roll=0, head_pitch=2)
    base = combat_base()
    end = dict(base); end['face'] = {}
    end.update(pelvis_z=-0.06, head_pitch=0)
    with_face(end, 'focus')
    frames = keyclip(dur, [(0.0, sp), (0.22, shake1), (0.36, shake2), (0.50, shake3), (dur, end)])
    mk = [{'name': 'stun_shake', 'time': 0.22, 'frame': 1 + round(0.22 * 30)},
          {'name': 'stun_recovered', 'time': 0.7, 'frame': 1 + round(0.7 * 30)}]
    return frames, mk, 'stun_hold', 'combat_ready'
register('stun_end', 0.8, 'one_shot', 'in_place', 'base', 'stun_hold', 'combat_ready', builder=build_stun_end)


def build_knockback():
    dur = 0.8
    base = combat_base()
    impact = dict(base); impact['face'] = {}
    impact.update(pelvis_z=-0.06, pelvis_y=0.05, pelvis_pitch=-10, spine1_pitch=-16, spine2_pitch=-12, spine3_pitch=-6,
                  neck_pitch=4, head_pitch=10, head_yaw=4,
                  hand_L_x=0.28, hand_L_y=-0.34, hand_L_z=1.34,
                  hand_R_x=-0.28, hand_R_y=-0.34, hand_R_z=1.28,
                  pole_L_x=0.5, pole_L_y=0.35, pole_L_z=-0.25,
                  pole_R_x=-0.5, pole_R_y=0.35, pole_R_z=-0.25,
                  foot_L_x=0.14, foot_L_y=-0.04, foot_R_x=-0.15, foot_R_y=0.09,
                  grip_L=0.25, grip_R=0.25)
    with_face(impact, 'pain', jaw_open=0.3, brow_raise_L=0.5, brow_raise_R=0.5, squint_L=0.7, squint_R=0.7)
    step = dict(impact); step['face'] = {}
    step.update(pelvis_y=0.10, pelvis_z=-0.13, pelvis_pitch=-4, spine1_pitch=-6, spine2_pitch=-3,
                hand_L_x=0.32, hand_L_y=-0.26, hand_L_z=1.22,
                hand_R_x=-0.36, hand_R_y=-0.22, hand_R_z=1.14,
                foot_R_x=-0.17, foot_R_y=0.30, foot_R_yaw=-20, foot_R_z=0.095,
                foot_L_x=0.14, foot_L_y=-0.05, foot_L_yaw=12)
    with_face(step, 'pain', jaw_open=0.15, squint_L=0.5, squint_R=0.5)
    settle = dict(base); settle['face'] = {}
    settle.update(pelvis_y=0.035, pelvis_z=-0.10, spine1_pitch=6, spine2_pitch=4, head_pitch=2,
                  hand_L_x=0.26, hand_L_y=-0.34, hand_L_z=1.22,
                  hand_R_x=-0.32, hand_R_y=-0.14, hand_R_z=1.06,
                  foot_R_x=-0.16, foot_R_y=0.22, foot_R_yaw=-18)
    with_face(settle, 'focus')
    end = dict(base); end['face'] = {}
    end.update(foot_R_x=-0.16, foot_R_y=0.18, foot_R_yaw=-18)
    with_face(end, 'focus')
    frames = keyclip(dur, [(0.0, base), (0.10, impact), (0.28, step), (0.52, settle), (dur, end)])
    mk = [{'name': 'knockback_impact', 'time': 0.08, 'frame': 1 + round(0.08 * 30)},
          {'name': 'knockback_catch_step', 'time': 0.26, 'frame': 1 + round(0.26 * 30)},
          {'name': 'knockback_recover', 'time': 0.62, 'frame': 1 + round(0.62 * 30)}]
    return frames, mk, 'combat_ready', 'combat_ready'
register('knockback', 0.8, 'one_shot', 'in_place', 'base', 'combat_ready', 'combat_ready', builder=build_knockback)


def knockup_air_state():
    st = make_state(pelvis_z=0.34, pelvis_pitch=-10, pelvis_roll=4, pelvis_yaw=6,
                    spine1_pitch=-8, spine1_roll=5, spine2_pitch=-6, spine2_roll=4, spine3_pitch=-4,
                    neck_pitch=-4, head_pitch=-14, head_yaw=8, head_roll=4,
                    foot_L_x=0.18, foot_L_y=-0.08, foot_L_z=0.56, foot_L_pitch=28, foot_L_yaw=12,
                    foot_R_x=-0.19, foot_R_y=0.16, foot_R_z=0.68, foot_R_pitch=32, foot_R_yaw=-14,
                    knee_L_x=0.5, knee_L_y=-0.5, knee_R_x=-0.5, knee_R_y=-0.4,
                    arm_L_mode=0, arm_R_mode=0,
                    arm_L_fwd=58, arm_R_fwd=42, arm_L_out=55, arm_R_out=52,
                    elbow_L_bend=62, elbow_R_bend=48, arm_L_twist=-10, arm_R_twist=12,
                    grip_L=0.15, grip_R=0.15)
    with_face(st, 'surprise', brow_raise_L=0.8, brow_raise_R=0.8, jaw_open=0.3, squint_L=0.3, squint_R=0.3)
    return st


def build_knockup_start():
    dur = 0.6
    base = make_state(pelvis_z=-0.03, arm_L_out=5, arm_R_out=5, elbow_L_bend=12, elbow_R_bend=12, grip_L=0.2, grip_R=0.2)
    with_face(base, 'focus')
    crouch = make_state(pelvis_z=-0.20, pelvis_pitch=10, spine1_pitch=12, spine2_pitch=8,
                        arm_L_fwd=-30, arm_R_fwd=-30, arm_L_out=16, arm_R_out=16, elbow_L_bend=45, elbow_R_bend=45,
                        foot_L_x=0.13, foot_R_x=-0.13, grip_L=0.5, grip_R=0.5)
    with_face(crouch, 'surprise', jaw_open=0.15, brow_raise_L=0.5, brow_raise_R=0.5)
    launch = make_state(pelvis_z=0.26, pelvis_pitch=-8, spine1_pitch=-10, spine2_pitch=-6,
                        foot_L_x=0.16, foot_L_y=-0.02, foot_L_z=0.42, foot_L_pitch=25,
                        foot_R_x=-0.16, foot_R_y=0.06, foot_R_z=0.46, foot_R_pitch=28,
                        knee_L_x=0.45, knee_L_y=-0.5, knee_R_x=-0.45, knee_R_y=-0.5,
                        arm_L_mode=0, arm_R_mode=0,
                        arm_L_fwd=55, arm_R_fwd=45, arm_L_out=45, arm_R_out=40,
                        elbow_L_bend=55, elbow_R_bend=45, grip_L=0.2, grip_R=0.2)
    with_face(launch, 'surprise', jaw_open=0.35, brow_raise_L=0.9, brow_raise_R=0.9)
    air = knockup_air_state()
    frames = keyclip(dur, [(0.0, base), (0.16, crouch), (0.38, launch), (0.52, air), (dur, air)])
    mk = [{'name': 'knockup_launch', 'time': 0.16, 'frame': 1 + round(0.16 * 30)},
          {'name': 'knockup_airborne', 'time': 0.45, 'frame': 1 + round(0.45 * 30)}]
    return frames, mk, 'stand', 'knockup_air'
register('knockup_start', 0.6, 'one_shot', 'in_place', 'base', 'stand', 'knockup_air', builder=build_knockup_start)


def build_knockup_air():
    dur = 0.7
    ap = knockup_air_state()
    def fn(t, u):
        w = 2 * math.pi * u
        st = dict(ap); st['face'] = dict(ap.get('face', {}))
        st['pelvis_z'] = ap['pelvis_z'] + 0.018 * math.sin(w)
        st['pelvis_roll'] = ap['pelvis_roll'] + 5.0 * math.sin(w)
        st['pelvis_yaw'] = ap['pelvis_yaw'] + 4.0 * math.sin(w + 0.6)
        st['spine1_roll'] = ap['spine1_roll'] - 3.0 * math.sin(w)
        st['head_roll'] = ap['head_roll'] + 6.0 * math.sin(w + 0.8)
        st['head_pitch'] = ap['head_pitch'] + 4.0 * math.sin(w * 2)
        st['arm_L_fwd'] = ap['arm_L_fwd'] + 6.0 * math.sin(w)
        st['arm_R_fwd'] = ap['arm_R_fwd'] - 6.0 * math.sin(w)
        st['arm_L_out'] = ap['arm_L_out'] + 4.0 * math.sin(w + 0.7)
        st['arm_R_out'] = ap['arm_R_out'] + 4.0 * math.sin(w + 1.4)
        st['foot_L_z'] = ap['foot_L_z'] + 0.03 * math.sin(w + 0.5)
        st['foot_R_z'] = ap['foot_R_z'] + 0.03 * math.sin(w + 1.1)
        st['hair1_pitch'] = -18.0 + 5.0 * math.sin(w)
        st['hair2_pitch'] = -12.0 + 5.0 * math.sin(w - 0.5)
        return st
    frames = sample_proc(dur, fn)
    frames[-1] = (frames[-1][0], frames[0][1])
    mk = [{'name': 'knockup_air_wobble', 'time': 0.0, 'frame': 1}]
    return frames, mk, 'knockup_air', 'knockup_air'
register('knockup_air', 0.7, 'loop', 'in_place', 'base', 'knockup_air', 'knockup_air', builder=build_knockup_air)


# Ground poses: FK arms/legs; root stays fixed; pelvis carries body to the floor.
def lying_front_pose(arms_forward=False, face_pain=True, head_lift=0.0):
    st = make_state(
        leg_L_mode=0, leg_R_mode=0, arm_L_mode=0, arm_R_mode=0,
        pelvis_z=-0.785, pelvis_y=-0.06, pelvis_x=0.02, pelvis_pitch=90.0,
        spine1_pitch=3.0, spine2_pitch=2.0, spine3_pitch=0.0,
        neck_pitch=-6.0 - head_lift, head_pitch=-8.0 - head_lift * 1.5, head_yaw=26.0, head_roll=6.0,
        arm_L_out=64.0, arm_L_fwd=-8.0, arm_L_twist=-12.0, elbow_L_bend=26.0,
        arm_R_out=46.0, arm_R_fwd=-12.0, arm_R_twist=10.0, elbow_R_bend=42.0,
        thigh_L_pitch=0.0, thigh_R_pitch=0.0, thigh_L_roll=-5.0, thigh_R_roll=4.0,
        calf_L_bend=4.0, calf_R_bend=8.0, foot_L_fk_pitch=10.0, foot_R_fk_pitch=14.0,
        grip_L=0.2, grip_R=0.2,
    )
    if face_pain:
        with_face(st, 'pain', squint_L=0.6, squint_R=0.6, jaw_open=0.08, brow_lower_L=0.5, brow_lower_R=0.5)
    else:
        with_face(st, 'focus')
    return st


def lying_back_pose(kind='dead', test=False):
    st = make_state(
        leg_L_mode=0, leg_R_mode=0, arm_L_mode=0, arm_R_mode=0,
        pelvis_z=-0.785, pelvis_y=-0.05, pelvis_x=0.015, pelvis_pitch=-90.0,
        pelvis_roll=0.0,
        spine1_pitch=-2.0, spine2_pitch=-1.0, spine3_pitch=0.0,
        neck_pitch=3.0, head_pitch=6.0, head_yaw=30.0, head_roll=7.0,
        arm_L_out=56.0, arm_L_fwd=4.0, arm_L_twist=8.0, elbow_L_bend=28.0,
        arm_R_out=42.0, arm_R_fwd=-4.0, arm_R_twist=-8.0, elbow_R_bend=22.0,
        thigh_L_pitch=-4.0, thigh_R_pitch=-24.0, thigh_L_roll=-6.0, thigh_R_roll=8.0,
        calf_L_bend=6.0, calf_R_bend=58.0, foot_L_fk_pitch=-8.0, foot_R_fk_pitch=-22.0,
        grip_L=0.18, grip_R=0.22,
    )
    if kind == 'dead':
        with_face(st, 'pain', squint_L=0.8, squint_R=0.8, brow_lower_L=0.5, brow_lower_R=0.5, jaw_open=0.1)
    elif kind == 'sleep':
        st.update(head_yaw=48.0, head_roll=12.0, arm_L_out=34.0, elbow_L_bend=38.0,
                  arm_R_out=30.0, elbow_R_bend=52.0, thigh_R_pitch=-18.0, calf_R_bend=46.0)
        with_face(st, mouth_frown_L=0.0, mouth_frown_R=0.0, mouth_close=0.25)
        st['face']['blink_L'] = 1.0; st['face']['blink_R'] = 1.0
    return st


def build_knockdown_front():
    dur = 1.3
    stand = rest_state()
    hit = make_state(pelvis_z=-0.06, pelvis_pitch=10, spine1_pitch=14, spine2_pitch=10, spine3_pitch=5,
                     head_pitch=12, arm_L_fwd=22, arm_R_fwd=18, arm_L_out=18, arm_R_out=16,
                     elbow_L_bend=45, elbow_R_bend=42, grip_L=0.4, grip_R=0.4)
    with_face(hit, 'pain', jaw_open=0.25, brow_raise_L=0.5, brow_raise_R=0.5, squint_L=0.8, squint_R=0.8)
    knees = make_state(leg_L_mode=0, leg_R_mode=0, arm_L_mode=0, arm_R_mode=0,
                       pelvis_z=-0.48, pelvis_pitch=32, pelvis_y=-0.02,
                       spine1_pitch=20, spine2_pitch=14, spine3_pitch=6, head_pitch=10,
                       arm_L_fwd=50, arm_R_fwd=45, arm_L_out=25, arm_R_out=24,
                       elbow_L_bend=55, elbow_R_bend=52, grip_L=0.3, grip_R=0.3,
                       thigh_L_pitch=-12, thigh_R_pitch=-16, calf_L_bend=85, calf_R_bend=80,
                       foot_L_fk_pitch=35, foot_R_fk_pitch=32)
    with_face(knees, 'pain', jaw_open=0.18, squint_L=0.8, squint_R=0.8)
    brace = make_state(leg_L_mode=0, leg_R_mode=0, arm_L_mode=0, arm_R_mode=0,
                       pelvis_z=-0.62, pelvis_pitch=64, pelvis_y=-0.04,
                       spine1_pitch=10, spine2_pitch=8, spine3_pitch=3, head_pitch=-4, head_yaw=12,
                       arm_L_fwd=58, arm_R_fwd=52, arm_L_out=40, arm_R_out=36,
                       elbow_L_bend=48, elbow_R_bend=46, grip_L=0.2, grip_R=0.2,
                       thigh_L_pitch=6, thigh_R_pitch=2, calf_L_bend=48, calf_R_bend=52,
                       foot_L_fk_pitch=28, foot_R_fk_pitch=30)
    with_face(brace, 'pain', jaw_open=0.12, squint_L=0.9, squint_R=0.9)
    final = lying_front_pose()
    bounce = dict(final); bounce['face'] = dict(final.get('face', {}))
    bounce.update(pelvis_z=-0.77, pelvis_pitch=88, head_pitch=-14)
    frames = keyclip(dur, [(0.0, stand), (0.12, hit), (0.34, knees), (0.56, brace), (0.78, final),
                           (0.90, bounce), (0.98, final), (dur, final)])
    mk = [{'name': 'knockdown_hit', 'time': 0.12, 'frame': 1 + round(0.12 * 30)},
          {'name': 'knockdown_knees', 'time': 0.34, 'frame': 1 + round(0.34 * 30)},
          {'name': 'knockdown_floor', 'time': 0.80, 'frame': 1 + round(0.80 * 30)},
          {'name': 'knockdown_settle', 'time': 1.0, 'frame': 1 + round(1.0 * 30)}]
    return frames, mk, 'stand', 'prone_front'
register('knockdown_front', 1.3, 'one_shot', 'in_place', 'base', 'stand', 'prone_front', builder=build_knockdown_front)


def build_prone_front():
    dur = 1.2
    base = lying_front_pose()
    def fn(t, u):
        w = 2 * math.pi * u
        st = dict(base); st['face'] = dict(base.get('face', {}))
        st['spine1_pitch'] = base['spine1_pitch'] + 1.2 * math.sin(w * 2)
        st['spine2_pitch'] = base['spine2_pitch'] + 1.0 * math.sin(w * 2)
        st['head_pitch'] = base['head_pitch'] + 2.0 * math.sin(w * 2 + 0.6)
        st['head_yaw'] = base['head_yaw'] + 3.0 * math.sin(w)
        st['arm_L_out'] = base['arm_L_out'] + 1.5 * math.sin(w)
        st['arm_R_out'] = base['arm_R_out'] + 1.5 * math.sin(w + 0.8)
        st['thigh_L_roll'] = base['thigh_L_roll'] + 1.0 * math.sin(w)
        st['hair1_pitch'] = 2.0 * math.sin(w * 2)
        return st
    frames = sample_proc(dur, fn)
    frames[-1] = (frames[-1][0], frames[0][1])
    mk = [{'name': 'prone_breath', 'time': 0.0, 'frame': 1},
          {'name': 'prone_breath', 'time': 0.6, 'frame': 1 + round(0.6 * 30)}]
    return frames, mk, 'prone_front', 'prone_front'
register('prone_front', 1.2, 'loop', 'in_place', 'base', 'prone_front', 'prone_front', builder=build_prone_front)


def build_getup_front():
    dur = 1.4
    prone = lying_front_pose()
    push = make_state(leg_L_mode=0, leg_R_mode=0, arm_L_mode=0, arm_R_mode=0,
                      pelvis_z=-0.66, pelvis_pitch=70, pelvis_y=-0.03,
                      spine1_pitch=-12, spine2_pitch=-10, spine3_pitch=-4,
                      neck_pitch=-8, head_pitch=-10, head_yaw=14,
                      arm_L_out=48, arm_L_fwd=35, elbow_L_bend=75, arm_R_out=42, arm_R_fwd=38, elbow_R_bend=78,
                      thigh_L_pitch=20, thigh_R_pitch=10, calf_L_bend=75, calf_R_bend=62,
                      foot_L_fk_pitch=30, foot_R_fk_pitch=34, grip_L=0.25, grip_R=0.25)
    with_face(push, 'pain', squint_L=0.5, squint_R=0.5, jaw_open=0.1)
    kneel = make_state(leg_L_mode=1, leg_R_mode=1, arm_L_mode=1, arm_R_mode=1,
                       pelvis_z=-0.42, pelvis_pitch=20, pelvis_y=-0.02,
                       spine1_pitch=14, spine2_pitch=10, spine3_pitch=4, head_pitch=4,
                       foot_L_x=0.15, foot_L_y=-0.14, foot_L_yaw=10,
                       foot_R_x=-0.16, foot_R_y=0.20, foot_R_yaw=-14, foot_R_pitch=28, foot_R_z=0.155,
                       toe_R_pitch=-28, knee_L_x=0.3, knee_R_x=-0.3, knee_L_y=-0.9, knee_R_y=-0.9,
                       hand_L_x=0.24, hand_L_y=-0.30, hand_L_z=0.50,
                       hand_R_x=-0.24, hand_R_y=-0.28, hand_R_z=0.48,
                       pole_L_x=0.5, pole_L_y=0.2, pole_L_z=-0.2,
                       pole_R_x=-0.5, pole_R_y=0.2, pole_R_z=-0.2,
                       wrist_L_pitch=-35, wrist_R_pitch=-35, grip_L=0.25, grip_R=0.25)
    with_face(kneel, 'focus', squint_L=0.3, squint_R=0.3)
    crouch = make_state(pelvis_z=-0.26, pelvis_pitch=12, pelvis_y=-0.01,
                        spine1_pitch=12, spine2_pitch=8, head_pitch=2,
                        foot_L_x=0.15, foot_L_y=-0.10, foot_L_yaw=10,
                        foot_R_x=-0.15, foot_R_y=0.10, foot_R_yaw=-12,
                        knee_L_x=0.3, knee_R_x=-0.3, knee_L_y=-0.9, knee_R_y=-0.9,
                        arm_L_mode=0, arm_R_mode=0, arm_L_fwd=25, arm_R_fwd=20, arm_L_out=14, arm_R_out=14,
                        elbow_L_bend=45, elbow_R_bend=45, grip_L=0.3, grip_R=0.3)
    with_face(crouch, 'focus')
    end = combat_base()
    frames = keyclip(dur, [(0.0, prone), (0.22, push), (0.45, kneel), (0.68, crouch), (0.90, end), (dur, end)])
    mk = [{'name': 'getup_push', 'time': 0.20, 'frame': 1 + round(0.20 * 30)},
          {'name': 'getup_knee_plant', 'time': 0.45, 'frame': 1 + round(0.45 * 30)},
          {'name': 'getup_foot_plant', 'time': 0.70, 'frame': 1 + round(0.70 * 30)},
          {'name': 'getup_stand', 'time': 0.95, 'frame': 1 + round(0.95 * 30)}]
    return frames, mk, 'prone_front', 'combat_ready'
register('getup_front', 1.4, 'one_shot', 'in_place', 'base', 'prone_front', 'combat_ready', builder=build_getup_front)


def build_knockdown_back():
    dur = 1.3
    stand = rest_state()
    hit = make_state(pelvis_z=-0.06, pelvis_pitch=-8, pelvis_y=0.03, spine1_pitch=-16, spine2_pitch=-12, spine3_pitch=-6,
                     neck_pitch=6, head_pitch=10, arm_L_fwd=35, arm_R_fwd=30, arm_L_out=26, arm_R_out=24,
                     elbow_L_bend=40, elbow_R_bend=38, grip_L=0.35, grip_R=0.35)
    with_face(hit, 'pain', jaw_open=0.3, brow_raise_L=0.6, brow_raise_R=0.6, squint_L=0.8, squint_R=0.8)
    stagger = make_state(leg_L_mode=0, leg_R_mode=0, arm_L_mode=0, arm_R_mode=0,
                         pelvis_z=-0.30, pelvis_pitch=-38, pelvis_y=0.06,
                         spine1_pitch=-12, spine2_pitch=-8, head_pitch=-6, head_yaw=8,
                         arm_L_fwd=55, arm_R_fwd=50, arm_L_out=40, arm_R_out=38, elbow_L_bend=35, elbow_R_bend=32,
                         thigh_L_pitch=-28, thigh_R_pitch=-12, calf_L_bend=50, calf_R_bend=30,
                         foot_L_fk_pitch=12, foot_R_fk_pitch=8, grip_L=0.2, grip_R=0.2)
    with_face(stagger, 'pain', jaw_open=0.22, squint_L=0.8, squint_R=0.8)
    down = dict(lying_back_pose()); down['face'] = {}
    down.update(pelvis_z=-0.70, pelvis_pitch=-80, spine1_pitch=-8, spine2_pitch=-5, head_pitch=2, head_yaw=8,
                arm_L_fwd=20, arm_R_fwd=14, arm_L_out=48, arm_R_out=40, elbow_L_bend=30, elbow_R_bend=28,
                thigh_L_pitch=-12, thigh_R_pitch=-18, calf_L_bend=20, calf_R_bend=40)
    with_face(down, 'pain', jaw_open=0.16, squint_L=0.8, squint_R=0.8)
    final = lying_back_pose()
    bounce = dict(final); bounce['face'] = dict(final.get('face', {}))
    bounce.update(pelvis_z=-0.76, pelvis_pitch=-86, head_pitch=10)
    frames = keyclip(dur, [(0.0, stand), (0.12, hit), (0.36, stagger), (0.60, down), (0.78, final),
                           (0.90, bounce), (0.98, final), (dur, final)])
    mk = [{'name': 'knockdown_hit', 'time': 0.12, 'frame': 1 + round(0.12 * 30)},
          {'name': 'knockdown_stagger', 'time': 0.36, 'frame': 1 + round(0.36 * 30)},
          {'name': 'knockdown_floor', 'time': 0.82, 'frame': 1 + round(0.82 * 30)},
          {'name': 'knockdown_settle', 'time': 1.0, 'frame': 1 + round(1.0 * 30)}]
    return frames, mk, 'stand', 'prone_back'
register('knockdown_back', 1.3, 'one_shot', 'in_place', 'base', 'stand', 'prone_back', builder=build_knockdown_back)


def build_prone_back():
    dur = 1.2
    base = lying_back_pose()
    def fn(t, u):
        w = 2 * math.pi * u
        st = dict(base); st['face'] = dict(base.get('face', {}))
        st['spine1_pitch'] = base['spine1_pitch'] + 1.2 * math.sin(w * 2)
        st['spine2_pitch'] = base['spine2_pitch'] + 1.0 * math.sin(w * 2)
        st['head_yaw'] = base['head_yaw'] + 3.0 * math.sin(w)
        st['head_pitch'] = base['head_pitch'] + 1.5 * math.sin(w * 2 + 0.4)
        st['arm_L_out'] = base['arm_L_out'] + 1.5 * math.sin(w + 0.2)
        st['arm_R_out'] = base['arm_R_out'] + 1.5 * math.sin(w + 0.9)
        st['calf_R_bend'] = base['calf_R_bend'] + 2.0 * math.sin(w)
        st['hair1_pitch'] = 2.0 * math.sin(w * 2)
        return st
    frames = sample_proc(dur, fn)
    frames[-1] = (frames[-1][0], frames[0][1])
    mk = [{'name': 'prone_breath', 'time': 0.0, 'frame': 1},
          {'name': 'prone_breath', 'time': 0.6, 'frame': 1 + round(0.6 * 30)}]
    return frames, mk, 'prone_back', 'prone_back'
register('prone_back', 1.2, 'loop', 'in_place', 'base', 'prone_back', 'prone_back', builder=build_prone_back)


def build_getup_back():
    dur = 1.4
    prone = lying_back_pose()
    sit = make_state(leg_L_mode=0, leg_R_mode=0, arm_L_mode=0, arm_R_mode=0,
                     pelvis_z=-0.58, pelvis_pitch=-42, pelvis_y=-0.03,
                     spine1_pitch=12, spine2_pitch=10, spine3_pitch=4, neck_pitch=4, head_pitch=8, head_yaw=8,
                     arm_L_out=32, arm_L_fwd=-18, elbow_L_bend=55, arm_R_out=30, arm_R_fwd=-20, elbow_R_bend=58,
                     thigh_L_pitch=-48, thigh_R_pitch=-38, thigh_L_roll=-10, thigh_R_roll=8,
                     calf_L_bend=82, calf_R_bend=76, foot_L_fk_pitch=20, foot_R_fk_pitch=18,
                     grip_L=0.25, grip_R=0.25)
    with_face(sit, 'pain', squint_L=0.4, squint_R=0.4, jaw_open=0.1)
    crouch = make_state(pelvis_z=-0.34, pelvis_pitch=14, pelvis_y=-0.02,
                        spine1_pitch=16, spine2_pitch=10, head_pitch=2,
                        foot_L_x=0.15, foot_L_y=-0.08, foot_L_yaw=10,
                        foot_R_x=-0.15, foot_R_y=0.10, foot_R_yaw=-12,
                        knee_L_x=0.3, knee_R_x=-0.3, knee_L_y=-0.9, knee_R_y=-0.9,
                        arm_L_mode=0, arm_R_mode=0, arm_L_fwd=28, arm_R_fwd=24, arm_L_out=18, arm_R_out=16,
                        elbow_L_bend=45, elbow_R_bend=45, grip_L=0.3, grip_R=0.3)
    with_face(crouch, 'focus')
    end = combat_base()
    frames = keyclip(dur, [(0.0, prone), (0.25, sit), (0.52, crouch), (0.95, end), (dur, end)])
    mk = [{'name': 'getup_sit_up', 'time': 0.22, 'frame': 1 + round(0.22 * 30)},
          {'name': 'getup_crouch', 'time': 0.52, 'frame': 1 + round(0.52 * 30)},
          {'name': 'getup_stand', 'time': 0.96, 'frame': 1 + round(0.96 * 30)}]
    return frames, mk, 'prone_back', 'combat_ready'
register('getup_back', 1.4, 'one_shot', 'in_place', 'base', 'prone_back', 'combat_ready', builder=build_getup_back)


def build_sleep_start():
    dur = 1.1
    stand = make_state(pelvis_z=-0.02, spine1_pitch=2, arm_L_out=5, arm_R_out=5, elbow_L_bend=12, elbow_R_bend=12)
    with_face(stand, 'focus')
    sit = make_state(leg_L_mode=0, leg_R_mode=0, arm_L_mode=0, arm_R_mode=0,
                     pelvis_z=-0.48, pelvis_pitch=-20, spine1_pitch=14, spine2_pitch=10, head_pitch=10, head_yaw=12,
                     arm_L_out=25, arm_L_fwd=-10, elbow_L_bend=38, arm_R_out=25, arm_R_fwd=-10, elbow_R_bend=40,
                     thigh_L_pitch=-65, thigh_R_pitch=-55, calf_L_bend=95, calf_R_bend=90,
                     foot_L_fk_pitch=-5, foot_R_fk_pitch=-5)
    with_face(sit, 'concern_sadness', squint_L=0.4, squint_R=0.4, jaw_open=0.18)
    lie = lying_back_pose('sleep')
    with_face(lie, 'sleep' if False else None)
    lie.update(head_yaw=48, head_roll=12, arm_L_out=34, elbow_L_bend=38, arm_R_out=30, elbow_R_bend=52,
               thigh_R_pitch=-18, calf_R_bend=46)
    lie['face'] = {'blink_L': 1.0, 'blink_R': 1.0, 'mouth_close': 0.25}
    settle = dict(lie); settle['face'] = dict(lie['face'])
    settle.update(pelvis_z=-0.78, pelvis_pitch=-88)
    frames = keyclip(dur, [(0.0, stand), (0.28, sit), (0.62, lie), (0.80, settle), (dur, lie)])
    mk = [{'name': 'sleep_lie_down', 'time': 0.55, 'frame': 1 + round(0.55 * 30)},
          {'name': 'sleep_ready', 'time': 0.9, 'frame': 1 + round(0.9 * 30)}]
    return frames, mk, 'stand', 'sleep_loop_pose'
register('sleep_start', 1.1, 'one_shot', 'in_place', 'base', 'stand', 'sleep_loop_pose', builder=build_sleep_start)


def build_sleep_loop():
    dur = 2.0
    base = lying_back_pose('sleep')
    # base already carries blink=1; we add breathing
    def fn(t, u):
        w = 2 * math.pi * u
        b = math.sin(w * 2)
        st = dict(base); st['face'] = dict(base.get('face', {}))
        st['spine1_pitch'] = base['spine1_pitch'] - 1.5 + 1.6 * b
        st['spine2_pitch'] = base['spine2_pitch'] + 1.2 * b
        st['pelvis_z'] = base['pelvis_z'] + 0.002 * b
        st['head_pitch'] = base['head_pitch'] + 1.0 * b
        st['head_roll'] = base['head_roll'] + 1.2 * math.sin(w)
        st['arm_L_out'] = base['arm_L_out'] + 1.0 * b
        st['arm_R_out'] = base['arm_R_out'] + 1.2 * b
        st['calf_R_bend'] = base['calf_R_bend'] + 1.5 * b
        st['hair1_pitch'] = 1.5 * b
        st['face']['blink_L'] = 1.0; st['face']['blink_R'] = 1.0
        return st
    frames = sample_proc(dur, fn)
    frames[-1] = (frames[-1][0], frames[0][1])
    mk = [{'name': 'sleep_breath', 'time': 0.0, 'frame': 1},
          {'name': 'sleep_breath', 'time': 1.0, 'frame': 1 + round(1.0 * 30)}]
    return frames, mk, 'sleep_loop_pose', 'sleep_loop_pose'
register('sleep_loop', 2.0, 'loop', 'in_place', 'base', 'sleep_loop_pose', 'sleep_loop_pose', builder=build_sleep_loop)


def build_sleep_end():
    dur = 1.1
    lie = lying_back_pose('sleep')
    wake = dict(lie); wake['face'] = {}
    wake.update(head_yaw=20, head_roll=4, head_pitch=2, arm_R_fwd=-8, elbow_R_bend=45)
    with_face(wake, 'focus', squint_L=0.6, squint_R=0.6, jaw_open=0.14)
    sit = make_state(leg_L_mode=0, leg_R_mode=0, arm_L_mode=0, arm_R_mode=0,
                     pelvis_z=-0.50, pelvis_pitch=-24, pelvis_y=-0.02,
                     spine1_pitch=12, spine2_pitch=8, head_pitch=4, head_yaw=6,
                     arm_L_out=24, arm_L_fwd=-12, elbow_L_bend=36, arm_R_out=26, arm_R_fwd=-16, elbow_R_bend=48,
                     thigh_L_pitch=-58, thigh_R_pitch=-52, calf_L_bend=92, calf_R_bend=88,
                     foot_L_fk_pitch=-6, foot_R_fk_pitch=-6, grip_L=0.2, grip_R=0.2)
    with_face(sit, 'focus', squint_L=0.35, squint_R=0.35)
    crouch = make_state(pelvis_z=-0.32, pelvis_pitch=12, pelvis_y=-0.01,
                        spine1_pitch=10, spine2_pitch=6, head_pitch=0,
                        foot_L_x=0.14, foot_L_y=-0.06, foot_R_x=-0.15, foot_R_y=0.09,
                        arm_L_mode=0, arm_R_mode=0, arm_L_fwd=18, arm_R_fwd=15, arm_L_out=12, arm_R_out=12,
                        elbow_L_bend=38, elbow_R_bend=38, grip_L=0.25, grip_R=0.25)
    with_face(crouch, 'focus')
    end = combat_base()
    frames = keyclip(dur, [(0.0, lie), (0.20, wake), (0.46, sit), (0.72, crouch), (dur, end)])
    mk = [{'name': 'sleep_wake', 'time': 0.16, 'frame': 1 + round(0.16 * 30)},
          {'name': 'sleep_sit_up', 'time': 0.42, 'frame': 1 + round(0.42 * 30)},
          {'name': 'sleep_stand', 'time': 0.85, 'frame': 1 + round(0.85 * 30)}]
    return frames, mk, 'sleep_loop_pose', 'combat_ready'
register('sleep_end', 1.1, 'one_shot', 'in_place', 'base', 'sleep_loop_pose', 'combat_ready', builder=build_sleep_end)


def build_death_front():
    dur = 1.7
    stand = rest_state()
    hit = make_state(pelvis_z=-0.04, pelvis_pitch=6, spine1_pitch=16, spine2_pitch=12, spine3_pitch=6,
                     head_pitch=10, arm_L_fwd=18, arm_R_fwd=14, arm_L_out=20, arm_R_out=18,
                     elbow_L_bend=35, elbow_R_bend=32, grip_L=0.4, grip_R=0.4)
    with_face(hit, 'pain', jaw_open=0.35, brow_raise_L=0.6, brow_raise_R=0.6, squint_L=0.9, squint_R=0.9)
    buckle = make_state(leg_L_mode=0, leg_R_mode=0, arm_L_mode=0, arm_R_mode=0,
                        pelvis_z=-0.48, pelvis_pitch=30, pelvis_y=-0.02, pelvis_roll=4,
                        spine1_pitch=22, spine2_pitch=16, spine3_pitch=8, head_pitch=6, head_yaw=8,
                        arm_L_fwd=44, arm_R_fwd=36, arm_L_out=26, arm_R_out=22, elbow_L_bend=62, elbow_R_bend=50,
                        thigh_L_pitch=-14, thigh_R_pitch=-20, calf_L_bend=88, calf_R_bend=82,
                        foot_L_fk_pitch=36, foot_R_fk_pitch=32, grip_L=0.2, grip_R=0.2)
    with_face(buckle, 'pain', jaw_open=0.28, squint_L=1.0, squint_R=0.95)
    collapse = make_state(leg_L_mode=0, leg_R_mode=0, arm_L_mode=0, arm_R_mode=0,
                          pelvis_z=-0.64, pelvis_pitch=66, pelvis_y=-0.04, pelvis_roll=6,
                          spine1_pitch=12, spine2_pitch=8, spine3_pitch=3, head_pitch=-4, head_yaw=18,
                          arm_L_fwd=55, arm_R_fwd=48, arm_L_out=42, arm_R_out=36, elbow_L_bend=48, elbow_R_bend=44,
                          thigh_L_pitch=8, thigh_R_pitch=2, calf_L_bend=45, calf_R_bend=52,
                          foot_L_fk_pitch=26, foot_R_fk_pitch=28, grip_L=0.15, grip_R=0.15)
    with_face(collapse, 'pain', jaw_open=0.18, squint_L=1.0, squint_R=1.0)
    final = lying_front_pose()
    # distinct final contact: head turned further, one arm bent toward head
    final.update(pelvis_roll=5, head_yaw=34, head_roll=9, arm_L_out=58, arm_L_fwd=24, elbow_L_bend=68,
                 arm_R_out=52, arm_R_fwd=-16, elbow_R_bend=32, thigh_R_roll=9, calf_L_bend=12)
    final['face'] = {'blink_L': 0.85, 'blink_R': 0.85, 'squint_L': 0.9, 'squint_R': 0.9, 'jaw_open': 0.06,
                     'brow_lower_L': 0.5, 'brow_lower_R': 0.5, 'mouth_frown_L': 0.3, 'mouth_frown_R': 0.3}
    bounce = dict(final); bounce['face'] = dict(final['face'])
    bounce.update(pelvis_z=-0.765, pelvis_pitch=87, head_pitch=-10)
    settle = dict(final); settle['face'] = dict(final['face'])
    frames = keyclip(dur, [(0.0, stand), (0.14, hit), (0.40, buckle), (0.68, collapse), (0.95, final),
                           (1.10, bounce), (1.24, final), (dur, final)])
    mk = [{'name': 'death_front_impact', 'time': 0.12, 'frame': 1 + round(0.12 * 30)},
          {'name': 'death_front_buckle', 'time': 0.40, 'frame': 1 + round(0.40 * 30)},
          {'name': 'death_front_floor', 'time': 1.02, 'frame': 1 + round(1.02 * 30)},
          {'name': 'death_front_still', 'time': 1.3, 'frame': 1 + round(1.3 * 30)}]
    return frames, mk, 'stand', 'dead_front'
register('death_front', 1.7, 'one_shot', 'in_place', 'base', 'stand', 'dead_front', builder=build_death_front)


def build_death_back():
    dur = 1.7
    stand = rest_state()
    hit = make_state(pelvis_z=-0.05, pelvis_y=0.04, pelvis_pitch=-12, spine1_pitch=-20, spine2_pitch=-14, spine3_pitch=-7,
                     neck_pitch=10, head_pitch=14, head_yaw=-6, arm_L_fwd=48, arm_R_fwd=40, arm_L_out=32, arm_R_out=28,
                     elbow_L_bend=42, elbow_R_bend=36, grip_L=0.25, grip_R=0.25)
    with_face(hit, 'pain', jaw_open=0.35, brow_raise_L=0.7, brow_raise_R=0.7, squint_L=0.9, squint_R=0.9)
    stagger = make_state(leg_L_mode=0, leg_R_mode=0, arm_L_mode=0, arm_R_mode=0,
                         pelvis_z=-0.28, pelvis_pitch=-40, pelvis_y=0.07, pelvis_roll=-5,
                         spine1_pitch=-14, spine2_pitch=-10, spine3_pitch=-4, head_pitch=-8, head_yaw=-12,
                         arm_L_fwd=62, arm_R_fwd=50, arm_L_out=48, arm_R_out=40, elbow_L_bend=34, elbow_R_bend=28,
                         thigh_L_pitch=-34, thigh_R_pitch=-16, calf_L_bend=55, calf_R_bend=28,
                         foot_L_fk_pitch=12, foot_R_fk_pitch=6, grip_L=0.15, grip_R=0.15)
    with_face(stagger, 'pain', jaw_open=0.25, squint_L=1.0, squint_R=0.95)
    down = dict(lying_back_pose())
    down['face'] = dict(down.get('face', {}))
    down.update(pelvis_z=-0.70, pelvis_pitch=-82, pelvis_roll=-3, spine1_pitch=-10, spine2_pitch=-6,
                head_pitch=2, head_yaw=12, arm_L_fwd=26, arm_R_fwd=18, arm_L_out=52, arm_R_out=44,
                elbow_L_bend=32, elbow_R_bend=26, thigh_L_pitch=-12, thigh_R_pitch=-20,
                calf_L_bend=22, calf_R_bend=44)
    final = lying_back_pose()
    # distinct back death contact: right arm overhead-ish, left leg bent more, head rolled opposite
    final.update(pelvis_roll=-4, head_yaw=-24, head_roll=-9, arm_L_out=68, arm_L_fwd=-8, arm_L_twist=-15,
                 elbow_L_bend=18, arm_R_out=64, arm_R_fwd=18, elbow_R_bend=42,
                 thigh_L_pitch=-18, calf_L_bend=38, thigh_R_pitch=-6, calf_R_bend=10,
                 foot_L_fk_pitch=-16, foot_R_fk_pitch=-6)
    final['face'] = {'blink_L': 0.85, 'blink_R': 0.85, 'squint_L': 0.9, 'squint_R': 0.9, 'jaw_open': 0.05,
                     'brow_lower_L': 0.5, 'brow_lower_R': 0.5}
    bounce = dict(final); bounce['face'] = dict(final['face'])
    bounce.update(pelvis_z=-0.765, pelvis_pitch=-87, head_pitch=12)
    frames = keyclip(dur, [(0.0, stand), (0.14, hit), (0.42, stagger), (0.70, down), (0.96, final),
                           (1.10, bounce), (1.24, final), (dur, final)])
    mk = [{'name': 'death_back_impact', 'time': 0.12, 'frame': 1 + round(0.12 * 30)},
          {'name': 'death_back_stagger', 'time': 0.42, 'frame': 1 + round(0.42 * 30)},
          {'name': 'death_back_floor', 'time': 1.02, 'frame': 1 + round(1.02 * 30)},
          {'name': 'death_back_still', 'time': 1.3, 'frame': 1 + round(1.3 * 30)}]
    return frames, mk, 'stand', 'dead_back'
register('death_back', 1.7, 'one_shot', 'in_place', 'base', 'stand', 'dead_back', builder=build_death_back)


def build_dead_pose(which):
    # exact final pose of death clip (computed from the same builder result)
    if which == 'front':
        fr = build_death_front()[0][-1][1]
    else:
        fr = build_death_back()[0][-1][1]
    st = json.loads(json.dumps(fr, default=lambda o: list(o) if hasattr(o, '__iter__') else o)) if False else fr
    # freeze into a one-frame action
    return [(1, st)], [{'name': 'held_dead_pose', 'time': 0.0, 'frame': 1}], f'dead_{which}', f'dead_{which}'
register('dead_front', 0.0, 'pose', 'in_place', 'pose', 'dead_front', 'dead_front', builder=lambda: build_dead_pose('front'))
register('dead_back', 0.0, 'pose', 'in_place', 'pose', 'dead_back', 'dead_back', builder=lambda: build_dead_pose('back'))


def build_respawn():
    dur = 1.5
    # collapsed low crouch with head down, arms hugging
    low = make_state(pelvis_z=-0.42, pelvis_pitch=22, pelvis_y=-0.02,
                     spine1_pitch=26, spine2_pitch=20, spine3_pitch=10,
                     neck_pitch=16, head_pitch=20,
                     foot_L_x=0.15, foot_L_y=-0.04, foot_L_yaw=12,
                     foot_R_x=-0.15, foot_R_y=0.06, foot_R_yaw=-14,
                     knee_L_x=0.3, knee_R_x=-0.3, knee_L_y=-0.9, knee_R_y=-0.9,
                     arm_L_mode=1, hand_L_x=0.10, hand_L_y=-0.28, hand_L_z=1.02,
                     pole_L_x=0.5, pole_L_y=0.2, pole_L_z=-0.25, wrist_L_pitch=-35,
                     arm_R_mode=1, hand_R_x=-0.10, hand_R_y=-0.28, hand_R_z=1.02,
                     pole_R_x=-0.5, pole_R_y=0.2, pole_R_z=-0.25, wrist_R_pitch=-35,
                     grip_L=0.65, grip_R=0.65)
    with_face(low, jaw_open=0.05)
    low['face'].update({'blink_L': 1.0, 'blink_R': 1.0})
    twitch = dict(low); twitch['face'] = dict(low['face'])
    twitch.update(pelvis_z=-0.40, head_pitch=8, head_yaw=6, spine1_pitch=20, spine2_pitch=14,
                  hand_L_z=1.06, hand_R_z=1.05)
    with_face(twitch, 'focus', jaw_open=0.15)
    twitch['face']['blink_L'] = 0.25; twitch['face']['blink_R'] = 0.25
    unfold = make_state(pelvis_z=-0.30, pelvis_pitch=12, pelvis_y=-0.01,
                        spine1_pitch=12, spine2_pitch=8, spine3_pitch=4, neck_pitch=2, head_pitch=2, head_yaw=0,
                        foot_L_x=0.15, foot_L_y=-0.04, foot_L_yaw=12,
                        foot_R_x=-0.15, foot_R_y=0.06, foot_R_yaw=-14,
                        knee_L_x=0.3, knee_R_x=-0.3, knee_L_y=-0.9, knee_R_y=-0.9,
                        arm_L_mode=0, arm_R_mode=0,
                        arm_L_fwd=25, arm_R_fwd=25, arm_L_out=24, arm_R_out=24,
                        elbow_L_bend=58, elbow_R_bend=58, grip_L=0.4, grip_R=0.4)
    with_face(unfold, 'focus', squint_L=0.3, squint_R=0.3, jaw_open=0.12)
    rise = make_state(pelvis_z=-0.12, pelvis_pitch=5, spine1_pitch=6, spine2_pitch=4,
                      foot_L_x=0.14, foot_L_y=-0.05, foot_L_yaw=10,
                      foot_R_x=-0.15, foot_R_y=0.07, foot_R_yaw=-12,
                      arm_L_mode=0, arm_R_mode=0,
                      arm_L_fwd=8, arm_R_fwd=8, arm_L_out=30, arm_R_out=28,
                      elbow_L_bend=35, elbow_R_bend=35, grip_L=0.3, grip_R=0.3)
    with_face(rise, 'focus')
    ready = combat_base()
    ready['face'] = {}
    with_face(ready, 'focus', squint_L=0.15, squint_R=0.15)
    frames = keyclip(dur, [(0.0, low), (0.14, twitch), (0.40, unfold), (0.72, rise), (1.05, ready), (dur, ready)])
    mk = [{'name': 'respawn_activate', 'time': 0.14, 'frame': 1 + round(0.14 * 30)},
          {'name': 'respawn_unfold', 'time': 0.40, 'frame': 1 + round(0.40 * 30)},
          {'name': 'respawn_stand', 'time': 0.95, 'frame': 1 + round(0.95 * 30)},
          {'name': 'respawn_ready', 'time': 1.35, 'frame': 1 + round(1.35 * 30)}]
    return frames, mk, 'respawn_collapsed', 'combat_ready'
register('respawn', 1.5, 'one_shot', 'in_place', 'base', 'respawn_collapsed', 'combat_ready', builder=build_respawn)

# ----------------------------------------------------------------------------
# Social clips
# ----------------------------------------------------------------------------
def build_greet():
    dur = 1.2
    base = make_state(pelvis_z=-0.025, pelvis_x=0.01, pelvis_yaw=3, spine1_pitch=2,
                      foot_L_x=0.12, foot_L_y=-0.02, foot_L_yaw=8, foot_R_x=-0.13, foot_R_y=0.04, foot_R_yaw=-10,
                      arm_L_mode=1, hand_L_x=0.30, hand_L_y=-0.05, hand_L_z=0.94,
                      pole_L_x=0.4, pole_L_y=0.25, pole_L_z=-0.3, grip_L=0.2,
                      arm_R_mode=1, hand_R_x=-0.29, hand_R_y=-0.05, hand_R_z=0.94,
                      pole_R_x=-0.4, pole_R_y=0.25, pole_R_z=-0.3, grip_R=0.2)
    with_face(base, 'joy_confidence', mouth_smile_L=0.45, mouth_smile_R=0.45, mouth_wide=0.1)
    raise1 = dict(base); raise1['face'] = dict(base['face'])
    raise1.update(pelvis_x=0.02, spine1_roll=-3, spine1_yaw=-4, spine2_yaw=-3, head_yaw=4, head_pitch=-2, head_roll=3,
                  hand_R_x=-0.30, hand_R_y=-0.26, hand_R_z=1.46,
                  pole_R_x=-0.5, pole_R_y=0.3, pole_R_z=-0.25, wrist_R_pitch=10, grip_R=0.05,
                  hand_L_x=0.30, hand_L_y=-0.08, hand_L_z=0.96)
    with_face(raise1, 'joy_confidence', mouth_smile_L=0.75, mouth_smile_R=0.75, cheek_raise_L=0.5, cheek_raise_R=0.5, squint_L=0.2, squint_R=0.2)
    waveL = dict(raise1); waveL['face'] = dict(raise1['face'])
    waveL.update(hand_R_x=-0.40, hand_R_y=-0.28, hand_R_z=1.49, wrist_R_yaw=-18)
    waveR = dict(raise1); waveR['face'] = dict(raise1['face'])
    waveR.update(hand_R_x=-0.21, hand_R_y=-0.27, hand_R_z=1.48, wrist_R_yaw=16)
    return1 = dict(base); return1['face'] = {}
    return1.update(pelvis_x=0.01, head_pitch=1, hand_R_x=-0.30, hand_R_y=-0.10, hand_R_z=1.08, wrist_R_pitch=-10, grip_R=0.2)
    with_face(return1, 'joy_confidence', mouth_smile_L=0.6, mouth_smile_R=0.6, cheek_raise_L=0.35, cheek_raise_R=0.35)
    end = dict(base); end['face'] = {}
    with_face(end, 'focus', mouth_smile_L=0.25, mouth_smile_R=0.25)
    frames = keyclip(dur, [(0.0, base), (0.22, raise1), (0.44, waveL), (0.62, waveR), (0.78, waveL),
                           (0.92, return1), (dur, end)])
    mk = [{'name': 'greet_wave', 'time': 0.36, 'frame': 1 + round(0.36 * 30)},
          {'name': 'greet_nod', 'time': 0.60, 'frame': 1 + round(0.60 * 30)}]
    return frames, mk, 'stand', 'stand'
register('greet', 1.2, 'one_shot', 'in_place', 'base', 'stand', 'stand', builder=build_greet)


def build_victory():
    dur = 1.5
    base = make_state(pelvis_z=-0.03, pelvis_yaw=4, arm_L_mode=1, hand_L_x=0.30, hand_L_y=-0.06, hand_L_z=0.94,
                      arm_R_mode=1, hand_R_x=-0.30, hand_R_y=-0.06, hand_R_z=0.94, grip_L=0.25, grip_R=0.25,
                      foot_L_x=0.125, foot_L_y=-0.02, foot_R_x=-0.135, foot_R_y=0.05)
    with_face(base, 'joy_confidence', mouth_smile_L=0.5, mouth_smile_R=0.5)
    crouch = dict(base); crouch['face'] = dict(base['face'])
    crouch.update(pelvis_z=-0.12, spine1_pitch=6, spine2_pitch=4,
                  hand_L_x=0.34, hand_L_y=-0.10, hand_L_z=0.92,
                  hand_R_x=-0.33, hand_R_y=-0.14, hand_R_z=0.98, grip_R=0.8)
    with_face(crouch, 'joy_confidence', mouth_smile_L=0.6, mouth_smile_R=0.6, jaw_open=0.1)
    pump = dict(base); pump['face'] = {}
    pump.update(pelvis_z=-0.02, pelvis_pitch=-2, spine1_pitch=-5, spine2_pitch=-4, spine3_pitch=-2, head_pitch=-6,
                hand_R_x=-0.25, hand_R_y=-0.16, hand_R_z=1.72, pole_R_x=-0.48, pole_R_y=0.30, pole_R_z=-0.20,
                wrist_R_pitch=-10, grip_R=0.9,
                hand_L_x=0.40, hand_L_y=-0.14, hand_L_z=1.10, pole_L_x=0.55, pole_L_y=0.30, pole_L_z=-0.25,
                grip_L=0.55, blade_extend=0.14,
                foot_L_x=0.14, foot_R_x=-0.15, foot_R_y=0.07)
    with_face(pump, 'joy_confidence', mouth_smile_L=1.0, mouth_smile_R=1.0, cheek_raise_L=0.8, cheek_raise_R=0.8,
              squint_L=0.45, squint_R=0.45, jaw_open=0.28, brow_raise_L=0.3, brow_raise_R=0.3)
    pump2 = dict(pump); pump2['face'] = dict(pump['face'])
    pump2.update(pelvis_z=-0.06, hand_R_z=1.62, spine1_pitch=-2, head_pitch=-3, blade_extend=0.14)
    hold = dict(pump); hold['face'] = dict(pump['face'])
    hold.update(pelvis_yaw=10, head_yaw=-8, hand_R_z=1.66, spine1_yaw=-4)
    with_face(hold, 'joy_confidence', mouth_smile_L=0.95, mouth_smile_R=0.95, cheek_raise_L=0.75, cheek_raise_R=0.75,
              squint_L=0.4, squint_R=0.4, jaw_open=0.18, brow_raise_L=0.25, brow_raise_R=0.25)
    settle = dict(base); settle['face'] = {}
    settle.update(pelvis_z=-0.04, blade_extend=0.0, hand_R_x=-0.30, hand_R_y=-0.10, hand_R_z=1.22, grip_R=0.45,
                  hand_L_x=0.31, hand_L_y=-0.08, hand_L_z=0.98, grip_L=0.3)
    with_face(settle, 'joy_confidence', mouth_smile_L=0.6, mouth_smile_R=0.6, cheek_raise_L=0.35, cheek_raise_R=0.35)
    frames = keyclip(dur, [(0.0, base), (0.18, crouch), (0.42, pump), (0.58, pump2), (0.78, hold),
                           (1.12, settle), (dur, base)])
    mk = [{'name': 'victory_peak', 'time': 0.40, 'frame': 1 + round(0.40 * 30)},
          {'name': 'victory_hold', 'time': 0.78, 'frame': 1 + round(0.78 * 30)},
          {'name': 'victory_relax', 'time': 1.20, 'frame': 1 + round(1.20 * 30)}]
    return frames, mk, 'stand', 'combat_ready'
register('victory', 1.5, 'one_shot', 'in_place', 'base', 'stand', 'combat_ready', builder=build_victory)


def build_defeat():
    dur = 1.3
    base = make_state(pelvis_z=-0.025, spine1_pitch=2, arm_L_mode=1, hand_L_x=0.30, hand_L_y=-0.05, hand_L_z=0.94,
                      arm_R_mode=1, hand_R_x=-0.30, hand_R_y=-0.05, hand_R_z=0.94, grip_L=0.2, grip_R=0.2,
                      foot_L_x=0.12, foot_L_y=-0.02, foot_R_x=-0.13, foot_R_y=0.04)
    with_face(base, 'focus')
    ache = dict(base); ache['face'] = {}
    ache.update(pelvis_z=-0.07, pelvis_pitch=4, spine1_pitch=10, spine2_pitch=8, spine3_pitch=4,
                neck_pitch=8, head_pitch=14, head_yaw=6, head_roll=4,
                hand_L_x=0.31, hand_L_y=-0.06, hand_L_z=0.92, grip_L=0.15,
                hand_R_x=-0.20, hand_R_y=-0.24, hand_R_z=1.44,
                pole_R_x=-0.45, pole_R_y=0.3, pole_R_z=-0.2, wrist_R_pitch=-15, wrist_R_yaw=-25, grip_R=0.5)
    with_face(ache, 'concern_sadness', jaw_open=0.16, brow_raise_L=0.5, brow_raise_R=0.5, squint_L=0.4, squint_R=0.4)
    slump = dict(base); slump['face'] = {}
    slump.update(pelvis_z=-0.09, pelvis_pitch=5, spine1_pitch=14, spine2_pitch=12, spine3_pitch=6,
                 neck_pitch=12, head_pitch=18, head_yaw=-8, head_roll=-3,
                 hand_L_x=0.30, hand_L_y=-0.03, hand_L_z=0.90,
                 hand_R_x=-0.10, hand_R_y=-0.28, hand_R_z=1.28,
                 pole_R_x=-0.4, pole_R_y=0.25, pole_R_z=-0.25, wrist_R_pitch=-55, grip_R=0.7)
    with_face(slump, 'concern_sadness', mouth_frown_L=0.6, mouth_frown_R=0.6, jaw_open=0.12, squint_L=0.3, squint_R=0.3)
    exhale = dict(slump); exhale['face'] = dict(slump['face'])
    exhale.update(pelvis_z=-0.12, spine1_pitch=17, spine2_pitch=14, head_pitch=21,
                  hand_R_x=-0.18, hand_R_y=-0.14, hand_R_z=1.10, wrist_R_pitch=-25, grip_R=0.4,
                  hand_L_x=0.30, hand_L_y=-0.02, hand_L_z=0.89)
    with_face(exhale, 'concern_sadness', mouth_frown_L=0.7, mouth_frown_R=0.7, jaw_open=0.22,
              brow_raise_L=0.4, brow_raise_R=0.4, squint_L=0.3, squint_R=0.3)
    lookup = dict(exhale); lookup['face'] = {}
    lookup.update(pelvis_z=-0.10, spine1_pitch=13, spine2_pitch=10, head_pitch=12, head_yaw=6,
                  hand_R_x=-0.28, hand_R_y=-0.08, hand_R_z=0.98, grip_R=0.25)
    with_face(lookup, 'concern_sadness', mouth_frown_L=0.45, mouth_frown_R=0.45, brow_raise_L=0.35, brow_raise_R=0.35)
    frames = keyclip(dur, [(0.0, base), (0.20, ache), (0.48, slump), (0.76, exhale), (0.96, lookup), (dur, lookup)])
    mk = [{'name': 'defeat_sigh', 'time': 0.70, 'frame': 1 + round(0.70 * 30)},
          {'name': 'defeat_settle', 'time': 1.05, 'frame': 1 + round(1.05 * 30)}]
    return frames, mk, 'stand', 'defeated_stand'
register('defeat', 1.3, 'one_shot', 'in_place', 'base', 'stand', 'defeated_stand', builder=build_defeat)


# ----------------------------------------------------------------------------
# Dialogue performance
# ----------------------------------------------------------------------------
def build_dialogue():
    align_path = os.path.join(HERE, '..', 'audio', 'dialogue_alignment.json')
    with open(align_path) as f:
        align = json.load(f)
    audio_dur = float(align['duration_s'])
    intervals = int(round(audio_dur * 30))
    dur = intervals / 30.0
    presets = {k: facial_preset(k) for k in ('neutral', 'focus', 'joy_confidence', 'anger', 'concern_sadness', 'surprise', 'pain')}

    def dbase():
        st = make_state(pelvis_z=-0.03, pelvis_x=0.012, pelvis_yaw=4, pelvis_pitch=2,
                        spine1_pitch=2, spine2_pitch=1.5,
                        foot_L_x=0.13, foot_L_y=-0.03, foot_L_yaw=10,
                        foot_R_x=-0.14, foot_R_y=0.05, foot_R_yaw=-12,
                        arm_L_mode=1, hand_L_x=0.29, hand_L_y=-0.05, hand_L_z=0.94,
                        pole_L_x=0.4, pole_L_y=0.25, pole_L_z=-0.30, wrist_L_pitch=-10, grip_L=0.2,
                        arm_R_mode=1, hand_R_x=-0.29, hand_R_y=-0.05, hand_R_z=0.94,
                        pole_R_x=-0.4, pole_R_y=0.25, pole_R_z=-0.30, wrist_R_pitch=-10, grip_R=0.2)
        return st

    def V(base, **kw):
        st = dict(base)
        st['face'] = {}
        st.update(kw)
        return st

    b0 = dbase()
    # 0.0 - phrase 1 "Operative Vex Seven online."
    p1a = V(b0, pelvis_z=-0.03, head_pitch=1, head_yaw=0,
            hand_R_x=-0.27, hand_R_y=-0.16, hand_R_z=1.18, wrist_R_pitch=-25, grip_R=0.3,
            hand_L_x=0.30, hand_L_y=-0.08, hand_L_z=0.96)
    p1b = V(p1a, hand_R_x=-0.34, hand_R_y=-0.30, hand_R_z=1.20, wrist_R_pitch=5, grip_R=0.15,
            spine1_yaw=-3, head_yaw=-3)
    p1c = V(p1b, hand_R_x=-0.32, hand_R_y=-0.22, hand_R_z=1.06, wrist_R_pitch=-5, spine1_yaw=0, head_yaw=0)
    # 2.76 - phrase 2 "I am holding this lane."
    p2a = V(b0, pelvis_x=-0.01, pelvis_yaw=0, spine1_yaw=4, spine2_yaw=3, head_yaw=8, head_pitch=0,
            spine1_roll=-2,
            hand_R_x=-0.24, hand_R_y=-0.06, hand_R_z=1.03,
            pole_R_x=-0.55, pole_R_y=0.15, pole_R_z=-0.25, wrist_R_pitch=-10, grip_R=0.45,
            hand_L_x=0.42, hand_L_y=-0.30, hand_L_z=1.20,
            pole_L_x=0.45, pole_L_y=0.35, pole_L_z=-0.25, wrist_L_pitch=-5, grip_L=0.1)
    p2b = V(p2a, hand_L_x=0.38, hand_L_y=-0.36, hand_L_z=1.16, hand_R_x=-0.25, hand_R_y=-0.07, hand_R_z=1.04,
            head_yaw=10)
    p2c = V(p2a, hand_L_x=0.32, hand_L_y=-0.20, hand_L_z=1.08, hand_R_x=-0.28, hand_R_y=-0.10, hand_R_z=1.00,
            head_yaw=4, spine1_yaw=0, spine2_yaw=0)
    # 4.86 - phrase 3 "Grid traffic is unstable, but I have the relay locked."
    p3a = V(b0, pelvis_z=-0.05, pelvis_pitch=4, pelvis_y=-0.02, spine1_pitch=9, spine2_pitch=6, spine3_pitch=2,
            spine1_yaw=2, spine2_yaw=2, head_pitch=6, head_yaw=6,
            hand_L_x=0.30, hand_L_y=-0.41, hand_L_z=1.24,
            pole_L_x=0.5, pole_L_y=0.35, pole_L_z=-0.2, wrist_L_pitch=-5, grip_L=0.25,
            hand_R_x=0.02, hand_R_y=-0.39, hand_R_z=1.10,
            pole_R_x=-0.5, pole_R_y=0.3, pole_R_z=-0.25, wrist_R_pitch=-35, grip_R=0.35)
    p3b = V(p3a, hand_L_x=0.28, hand_L_y=-0.36, hand_L_z=1.18, hand_R_x=-0.04, hand_R_y=-0.37, hand_R_z=1.20,
            grip_R=0.65, grip_L=0.35, spine1_pitch=8, head_pitch=4, head_yaw=8, pelvis_z=-0.045,
            spine1_yaw=5, spine2_yaw=4)
    p3c = V(p3b, hand_L_x=0.26, hand_L_y=-0.30, hand_L_z=1.10, hand_R_x=-0.08, hand_R_y=-0.34, hand_R_z=1.16,
            grip_R=0.55, head_yaw=4, head_pitch=5)
    # 8.99 - phrase 4 "Rerouting power, now."
    p4pre = V(b0, pelvis_z=-0.045, spine1_pitch=6, spine2_pitch=4, head_pitch=6, head_yaw=4,
              hand_L_x=0.31, hand_L_y=-0.30, hand_L_z=1.16, grip_L=0.35,
              hand_R_x=-0.10, hand_R_y=-0.32, hand_R_z=1.16, wrist_R_pitch=-35, grip_R=0.3)
    p4a = V(p4pre, pelvis_z=-0.06, pelvis_y=-0.025, pelvis_yaw=8, spine1_pitch=9, spine1_yaw=6, spine2_pitch=6, spine2_yaw=5,
            spine3_yaw=4, head_pitch=10, head_yaw=8,
            hand_L_x=0.27, hand_L_y=-0.37, hand_L_z=1.22,
            pole_L_x=0.5, pole_L_y=0.3, pole_L_z=-0.22, wrist_L_pitch=-35, grip_L=0.5,
            hand_R_x=0.16, hand_R_y=-0.34, hand_R_z=1.22,
            pole_R_x=-0.5, pole_R_y=0.3, pole_R_z=-0.25, wrist_R_pitch=-45, wrist_R_yaw=-25, grip_R=0.55)
    p4b = V(p4a, hand_R_x=0.11, hand_R_y=-0.36, hand_R_z=1.25, hand_L_z=1.24, wrist_R_roll=20,
            head_pitch=9, spine1_pitch=8, pelvis_z=-0.055)
    p4c = V(p4a, hand_R_x=-0.02, hand_R_y=-0.34, hand_R_z=1.20, hand_L_x=0.29, hand_L_y=-0.32, hand_L_z=1.18,
            grip_L=0.4, grip_R=0.35, head_pitch=5, head_yaw=4, spine1_yaw=2, spine2_yaw=2, pelvis_y=-0.01)
    # 11.5 - phrase 5 "Network stabilized."
    p5a = V(b0, pelvis_x=0.02, pelvis_z=-0.025, pelvis_yaw=5, spine1_pitch=1, spine2_pitch=0,
            head_pitch=-2, head_yaw=2, head_roll=2,
            hand_L_x=0.31, hand_L_y=-0.10, hand_L_z=0.96, grip_L=0.2,
            hand_R_x=-0.36, hand_R_y=-0.30, hand_R_z=1.14,
            pole_R_x=-0.5, pole_R_y=0.3, pole_R_z=-0.22, wrist_R_pitch=10, grip_R=0.08)
    nod = V(p5a, head_pitch=6, neck_pitch=3, hand_R_z=1.18, spine1_pitch=3)
    p5c = V(p5a, head_pitch=-1, hand_R_x=-0.34, hand_R_y=-0.24, hand_R_z=1.06, wrist_R_pitch=0)
    # 13.49 - phrase 6 "Nothing gets through me."
    p6a = V(b0, pelvis_x=0.015, pelvis_z=-0.035, pelvis_yaw=5, spine1_pitch=-1, spine2_pitch=-1,
            head_pitch=-2, head_yaw=-2,
            hand_L_x=0.35, hand_L_y=-0.19, hand_L_z=1.10,
            pole_L_x=0.55, pole_L_y=0.30, pole_L_z=-0.25, wrist_L_pitch=-45, grip_L=0.55,
            hand_R_x=-0.16, hand_R_y=-0.40, hand_R_z=1.30,
            pole_R_x=-0.5, pole_R_y=0.30, pole_R_z=-0.2, wrist_R_pitch=0, grip_R=0.08)
    p6b = V(p6a, hand_R_x=-0.15, hand_R_y=-0.43, hand_R_z=1.28, head_pitch=-1, head_yaw=0,
            hand_L_z=1.12, grip_L=0.6, spine1_pitch=-2)

    keyposes = [
        (0.0, b0),
        (0.45, p1a), (1.0, p1b), (1.55, p1b), (2.05, p1c), (2.55, p1c),
        (2.85, p2a), (3.35, p2b), (3.95, p2b), (4.35, p2c), (4.65, p2c),
        (4.95, p3a), (5.55, p3b), (6.15, p3b), (6.85, p3c), (7.55, p3c), (8.25, p3c), (8.65, p4pre),
        (9.05, p4a), (9.70, p4b), (10.35, p4a), (10.85, p4c), (11.25, p5a),
        (11.65, p5a), (12.05, nod), (12.45, nod), (12.90, p5c), (13.30, p5c),
        (13.65, p6a), (14.30, p6b), (15.25, p6b), (dur + 0.05, p6b),
    ]
    keyposes = [(min(t, dur), st) for t, st in keyposes]
    frames = keyclip(dur, keyposes)

    # expression preset timeline
    expr_tl = [(0.0, 'focus'), (4.70, 'concern_sadness'), (8.85, 'anger'), (11.25, 'joy_confidence'),
               (13.30, 'focus'), (14.35, 'joy_confidence')]
    mouth_keys = ('mouth_smile_L', 'mouth_smile_R', 'mouth_frown_L', 'mouth_frown_R', 'mouth_wide',
                  'mouth_pucker', 'mouth_funnel', 'mouth_close', 'lip_upper_raise', 'lip_lower_raise', 'jaw_open')

    def expr_at(t):
        idx = 0
        for i, (et, name) in enumerate(expr_tl):
            if t >= et - 0.12:
                idx = i
        prev_name = expr_tl[idx - 1][1] if idx > 0 else expr_tl[0][1]
        cur_name = expr_tl[idx][1]
        et = expr_tl[idx][0]
        a = smooth((t - (et - 0.12)) / 0.36) if idx > 0 else 1.0
        pv = presets.get(prev_name, {})
        cv = presets.get(cur_name, {})
        out = {}
        for k in set(pv) | set(cv):
            out[k] = pv.get(k, 0.0) * (1 - a) + cv.get(k, 0.0) * a
        return out

    words = align['words']
    vis = align['visemes']
    def active_viseme(t):
        for e in vis:
            if e['start'] <= t < e['end']:
                return e['viseme']
        return None

    blink_times = [0.9, 2.05, 3.45, 4.55, 6.15, 7.55, 8.75, 10.15, 11.35, 12.55, 13.85, 14.65]

    # gaze key timeline: (t, eye_yaw, eye_pitch, head_yaw_add, head_pitch_add)
    gaze_tl = [(0.0, 0, 0, 0, 0), (4.55, 0, 0, 0, 0), (4.95, 12, 7, 4, 3), (8.55, 12, 7, 4, 3),
               (9.0, 10, 12, 6, 6), (10.85, 10, 12, 6, 6), (11.35, 0, 0, 0, 0), (13.25, 0, 0, 0, 0),
               (13.65, 0, -1, 0, -1), (dur, 0, -1, 0, -1)]
    def gaze_at(t):
        idx = 0
        for i, g in enumerate(gaze_tl):
            if t >= g[0]:
                idx = i
        if idx == 0:
            return gaze_tl[0][1:]
        t0 = gaze_tl[idx - 1]; t1 = gaze_tl[idx]
        u = smooth((t - t0[0]) / max(1e-4, t1[0] - t0[0]))
        return tuple(t0[j] * (1 - u) + t1[j] * u for j in range(1, 5))

    for fr, st in frames:
        t = (fr - 1) / FPS
        # subtle breathing / life
        w = 2 * math.pi * t
        st['pelvis_z'] = st.get('pelvis_z', 0.0) + 0.0035 * math.sin(w * 0.9)
        st['spine2_pitch'] = st.get('spine2_pitch', 0.0) + 0.8 * math.sin(w * 0.9 + 0.5)
        st['hair1_pitch'] = -2.0 + 2.0 * math.sin(w * 0.7)
        st['hair1_roll'] = 2.0 * math.sin(w * 0.5 + 0.3)
        st['hair2_pitch'] = -2.0 * math.sin(w * 0.7 - 0.5)
        st['hair3_pitch'] = -1.5 * math.sin(w * 0.7 - 1.0)
        # gaze
        eyaw, epitch, hyaw_add, hpitch_add = gaze_at(t)
        eyaw += 1.0 * math.sin(w * 0.8)
        epitch += 0.6 * math.sin(w * 1.1)
        st['eye_yaw'] = eyaw
        st['eye_pitch'] = -epitch  # positive eye_pitch looks down in our rig; gaze_at pitch positive = down
        st['head_yaw'] = st.get('head_yaw', 0.0) + hyaw_add
        st['head_pitch'] = st.get('head_pitch', 0.0) + hpitch_add
        # expression
        face = expr_at(t)
        av = active_viseme(t)
        speaking = av is not None
        # reduce mouth shapes from expression while speaking
        if speaking:
            for k in mouth_keys:
                if k in face:
                    face[k] *= 0.28
            face[av] = max(face.get(av, 0.0), 0.92)
        else:
            # slight lip rest tension between words
            face['mouth_close'] = max(face.get('mouth_close', 0.0), 0.06)
        # blinks
        bval = blink_val(t, blink_times, 0.16)
        if bval > 0.001:
            face['blink_L'] = bval
            face['blink_R'] = bval
        # micro expressions for engagement
        face['brow_raise_L'] = min(1.0, face.get('brow_raise_L', 0.0) + 0.08 * math.sin(w * 1.3))
        face['brow_raise_R'] = min(1.0, face.get('brow_raise_R', 0.0) + 0.08 * math.sin(w * 1.3 + 0.2))
        st['face'] = face
    # markers from cue plan
    mk = [{'name': 'dialogue_audio_start', 'time': 0.0, 'frame': 1}]
    for ps in align['phrases']:
        name = 'phrase_' + str(len(mk))
        mk.append({'name': name + '_start', 'time': round(ps['start'], 3), 'frame': 1 + round(ps['start'] * 30)})
    mk.extend([
        {'name': 'emotion_shift_to_confidence', 'time': 11.495, 'frame': 1 + round(11.495 * 30)},
        {'name': 'gesture_reach_console', 'time': 8.989, 'frame': 1 + round(8.989 * 30)},
        {'name': 'gesture_guard_palm', 'time': 13.99, 'frame': 1 + round(13.99 * 30)},
        {'name': 'dialogue_end', 'time': round(dur, 3), 'frame': len(frames)},
    ])
    return frames, mk, 'stand', 'stand'
register('dialogue', 15.25, 'one_shot', 'in_place', 'base', 'stand', 'stand', builder=build_dialogue)


# ----------------------------------------------------------------------------
# Aim grid (9 static poses)
# ----------------------------------------------------------------------------
def build_aim(pitch_deg, yaw_deg):
    st = make_state(
        pelvis_z=-0.06, pelvis_yaw=8.0, pelvis_pitch=3.0, pelvis_x=0.0, pelvis_y=-0.01,
        spine1_pitch=2.0 + pitch_deg * 0.05, spine1_yaw=yaw_deg * 0.15, spine1_roll=yaw_deg * 0.03,
        spine2_pitch=2.0 + pitch_deg * 0.05, spine2_yaw=yaw_deg * 0.15, spine2_roll=yaw_deg * 0.03,
        spine3_pitch=pitch_deg * 0.04, spine3_yaw=yaw_deg * 0.12, spine3_roll=yaw_deg * 0.02,
        neck_yaw=yaw_deg * 0.12, neck_pitch=-pitch_deg * 0.08,
        head_yaw=yaw_deg * 0.20, head_pitch=-pitch_deg * 0.22,
        eye_yaw=yaw_deg * 0.12, eye_pitch=-pitch_deg * 0.28,
        foot_L_x=0.135, foot_L_y=-0.05, foot_L_yaw=11.0,
        foot_R_x=-0.145, foot_R_y=0.07, foot_R_yaw=-14.0,
        knee_L_x=0.24, knee_R_x=-0.24,
        arm_L_mode=1.0, arm_R_mode=1.0,
        pole_L_x=0.45, pole_L_y=0.36, pole_L_z=-0.25,
        hand_R_x=-0.30, hand_R_y=-0.30, hand_R_z=1.17,
        pole_R_x=-0.50, pole_R_y=0.30, pole_R_z=-0.22,
        wrist_R_pitch=-35.0, grip_R=0.45, grip_L=0.45,
        wrist_L_pitch=0.0, wrist_L_roll=0.0, wrist_L_yaw=0.0,
    )
    with_face(st, 'focus', brow_lower_L=0.55, brow_lower_R=0.55, squint_L=0.25, squint_R=0.25)
    # solve actual shoulder position for an accurate aim direction
    apply_state(SOLVER, st)
    sh = SOLVER.head('upperarm.L')
    yaw = RAD(yaw_deg); pitch = RAD(pitch_deg)
    dirv = Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
    target = sh + dirv * 0.49
    st['hand_L_x'] = target.x; st['hand_L_y'] = target.y; st['hand_L_z'] = target.z
    # keep arm slightly bent with pole downward/outward
    st['pole_L_x'] = 0.42; st['pole_L_y'] = 0.32; st['pole_L_z'] = -0.32
    mk = [{'name': 'aim_pose', 'time': 0.0, 'frame': 1}]
    return [(1, st)], mk, 'aim_ready', 'aim_ready'

PITCH_MAP = {'down': -35.0, 'level': 0.0, 'up': 35.0}
YAW_MAP = {'left': 60.0, 'center': 0.0, 'right': -60.0}
for pk, pv in PITCH_MAP.items():
    for yk, yv in YAW_MAP.items():
        cid = f'aim_{pk}_{yk}'
        register(cid, 0.0, 'pose', 'in_place', 'pose', 'aim_ready', 'aim_ready',
                 builder=lambda pv=pv, yv=yv: build_aim(pv, yv))


# ----------------------------------------------------------------------------
# Main build / bake loop
# ----------------------------------------------------------------------------
def main():
    global SOLVER
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    blend = os.path.abspath(argv[0]) if len(argv) > 0 else os.path.join(HERE, '..', 'Operative.blend')
    root = os.path.abspath(argv[1]) if len(argv) > 1 else os.path.abspath(os.path.join(HERE, '..', '..'))
    t0 = time.time()
    bpy.ops.wm.open_mainfile(filepath=blend)
    rig = bpy.data.objects['Operative_Rig']
    lod0 = bpy.data.objects['Operative_LOD0']
    SOLVER = PoseSolver(rig)
    # read required CSV
    csv_path = os.path.abspath(os.path.join(root, '..', 'required_animations.csv'))
    rows = []
    with open(csv_path, newline='') as f:
        for row in csv.DictReader(f):
            rows.append(row)
    required_ids = [r['id'] for r in rows]
    missing = [cid for cid in required_ids if cid not in CLIP_BUILDERS]
    extra = [cid for cid in CLIP_BUILDERS if cid not in required_ids]
    if missing or extra:
        print('MISSING', missing)
        print('EXTRA', extra)
        raise RuntimeError('Animation inventory mismatch')
    # remove old actions if rebuilding
    for a in list(bpy.data.actions):
        if a.name in required_ids or a.name.startswith('FACE_') or a.name.startswith('PRESET_'):
            bpy.data.actions.remove(a)
    manifest = {'fps': 30, 'units': 'meters', 'coordinate_system': 'Blender Z-up, character faces -Y, left +X',
                'entries': [], 'entries_by_id': {}}
    for row in rows:
        cid = row['id']
        meta = CLIP_META[cid]
        builder = CLIP_BUILDERS[cid]
        frames, markers, entry, exit_state = builder()
        # normalize state face dict presence
        for fr, st in frames:
            if 'face' not in st:
                st['face'] = {}
        action = write_action_frames(rig, SOLVER, cid, frames)
        # collect face animation
        face_vals = []
        has_face = False
        for fr, st in frames:
            fv = {k: float(v) for k, v in st.get('face', {}).items() if abs(float(v)) > 1e-4}
            if fv:
                has_face = True
            face_vals.append((fr, fv))
        face_action_name = None
        if has_face:
            face_action_name = 'FACE_' + cid
            write_shape_action(lod0, face_action_name, face_vals)
        # frames bounds
        first_frame = frames[0][0]; last_frame = frames[-1][0]
        frame_count = len(frames)
        is_pose = (row['form'] == 'pose')
        duration_s = 0.0 if is_pose else round((last_frame - first_frame) / 30.0, 4)
        loop_flag = (row['form'] == 'loop')
        # markers: ensure frame/time consistency
        norm_markers = []
        for m in markers:
            fr = int(m.get('frame', 1 + round(m.get('time', 0.0) * 30)))
            tm = round((fr - 1) / 30.0, 3)
            norm_markers.append({'name': m['name'], 'frame': fr, 'time_s': tm})
        # store metadata on action
        action['asset_id'] = cid
        action['form'] = row['form']
        action['root_movement'] = row['root_movement']
        action['layer'] = meta['layer']
        action['markers_json'] = json.dumps(norm_markers)
        action['duration_s'] = duration_s
        action['loop'] = loop_flag
        manifest['entries'].append({
            'id': cid,
            'form': row['form'],
            'root_movement': row['root_movement'],
            'required_duration_seconds': row['duration_seconds'],
            'required_behavior': row['required_behavior'],
            'source_action': cid,
            'facial_action': face_action_name,
            'export_file': f'export/animations/{cid}.fbx',
            'export_take': cid,
            'unreal_asset': f'/Game/Operative/Animations/{cid}',
            'frame_start': first_frame,
            'frame_end': last_frame,
            'frame_count': frame_count,
            'sample_rate_fps': 30,
            'duration_s': duration_s,
            'loop': loop_flag,
            'root_motion_policy': row['root_movement'],
            'root_motion_vector_m': meta.get('root_motion_vector_m', [0.0, 0.0, 0.0]),
            'intended_layer': meta['layer'],
            'event_markers': norm_markers,
            'entry_state': entry,
            'exit_state': exit_state,
            'nominal_speed_cm_s': meta.get('speed_cm_s'),
            'blender_pose': row['form'] in ('pose',),
        })
        if is_pose:
            manifest['entries'][-1]['pose_values'] = ('see source action ' + cid)
        manifest['entries_by_id'][cid] = manifest['entries'][-1]
        print('[anim] %-20s frames=%3d dur=%5.2f face=%-22s t=%.1fs' % (cid, frame_count, duration_s, str(face_action_name), time.time() - t0))
    # facial preset actions on shape key datablock
    preset_manifest = {}
    for pname in ('neutral', 'joy_confidence', 'anger', 'concern_sadness', 'surprise', 'pain', 'focus'):
        vals = facial_preset(pname)
        if pname == 'neutral':
            vals = {}
        write_shape_action(lod0, 'PRESET_' + pname, [(1, vals)])
        preset_manifest[pname] = vals
    # individual viseme preset actions
    viseme_manifest = {}
    for vk, params in VISEME_PARAMS.items():
        write_shape_action(lod0, 'PRESET_' + vk, [(1, {vk: 1.0})])
        viseme_manifest[vk] = {'shape_key': vk, 'phoneme_params': params}
    # save face docs
    docs_dir = os.path.join(root, 'docs')
    os.makedirs(docs_dir, exist_ok=True)
    with open(os.path.join(docs_dir, 'animation_manifest.json'), 'w') as f:
        json.dump(manifest, f, indent=2)
    with open(os.path.join(docs_dir, 'facial_presets.json'), 'w') as f:
        json.dump({'presets': preset_manifest, 'visemes': viseme_manifest,
                   'shape_keys': [kb.name for kb in lod0.data.shape_keys.key_blocks if kb.name != 'Basis']}, f, indent=2)
    # set default scene state to idle_relaxed
    rig.animation_data.action = bpy.data.actions['idle_relaxed']
    try:
        rig.animation_data.action_slot = bpy.data.actions['idle_relaxed'].slots[0]
    except Exception:
        pass
    if 'FACE_idle_relaxed' in bpy.data.actions:
        sk = lod0.data.shape_keys
        sk.animation_data.action = bpy.data.actions['FACE_idle_relaxed']
        try:
            sk.animation_data.action_slot = bpy.data.actions['FACE_idle_relaxed'].slots[0]
        except Exception:
            pass
    scene = bpy.context.scene
    scene.render.fps = 30
    scene.frame_start = 1
    scene.frame_end = 91
    scene.frame_set(1)
    # rest pose at frame 1 of idle is near-neutral; save
    bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True)
    print('[anim] SAVED', blend, 'entries', len(manifest['entries']), 'time %.1fs' % (time.time() - t0))

if __name__ == '__main__':
    main()
