"""Shared building blocks for clip authoring: base poses, gait generator, small helpers."""
import math

import skeleton_def as S
from clipdef import Clip, bell, clamp, kf, lerp, pulse, smooth
from pose import Pose

TAU = 2.0 * math.pi


def stand(**kw):
    """Relaxed standing base: arms hanging with a soft elbow, feet under the hips."""
    p = Pose()
    p.set(pelvis=(0, 0, -0.012), spine=(1.5, 0, 0), neck=(-1.0, 0, 0), head=(-1.0, 0, 0),
          arm_l=dict(hand=(0.245, 0.035, 0.935), pole=(0.5, 0.8, -0.3), wrist=(4, 0, 20)),
          arm_r=dict(hand=(-0.245, 0.035, 0.935), pole=(-0.5, 0.8, -0.3), wrist=(4, 0, -20)),
          leg_l=dict(foot=(0.10, 0.015, 0.0), pole=(0.14, -1, 0), yaw=6),
          leg_r=dict(foot=(-0.10, 0.015, 0.0), pole=(-0.14, -1, 0), yaw=-6),
          fingers_l=dict(curl=0.28, thumb=0.25, thumb_opp=0.15),
          fingers_r=dict(curl=0.28, thumb=0.25, thumb_opp=0.15))
    if kw:
        p.set(**kw)
    return p


def combat(**kw):
    """Ready stance: left foot forward, knees bent, torso turned, hands free in front."""
    p = stand()
    p.set(pelvis=(0.0, 0.01, -0.085), pelvis_rot=(4, -24, 0), spine=(9, 14, 0), neck=(-4, 8, 0), head=(-3, 6, 0),
          leg_l=dict(foot=(0.15, -0.17, 0.0), yaw=8, pole=(0.22, -1, 0)),
          leg_r=dict(foot=(-0.17, 0.17, 0.0), yaw=-38, pole=(-0.55, -1, 0), heel_lift=0.12),
          arm_l=dict(hand=(0.20, -0.34, 1.20), space="root", pole=(0.7, 0.3, -0.6), wrist=(-8, 0, 60)),
          arm_r=dict(hand=(-0.27, -0.16, 1.10), space="root", pole=(-0.7, 0.6, -0.5), wrist=(-10, 0, -70)),
          fingers_l=dict(curl=0.45, thumb=0.35, thumb_opp=0.3),
          fingers_r=dict(curl=0.55, thumb=0.4, thumb_opp=0.35))
    if kw:
        p.set(**kw)
    return p


def breathe(t, period=3.6, amp=1.0):
    """Breathing phase helper: returns 0..1 (0 = exhaled)."""
    return 0.5 - 0.5 * math.cos(TAU * t / period)


def add_breathing(p, t, period=3.6, amp=1.0, arms=True):
    b = breathe(t, period, amp)
    sp = p.spine
    p.set(spine=(sp[0] - 1.3 * amp * b, sp[1], sp[2]),
          clav_l=(p.clav_l[0] + 2.2 * amp * b, p.clav_l[1]),
          clav_r=(p.clav_r[0] + 2.2 * amp * b, p.clav_r[1]))
    if arms:
        for s, sx in (("l", 1.0), ("r", -1.0)):
            a = p["arm_" + s]
            if a.mode == "ik":
                h = a.hand
                a.hand = (h[0] + 0.004 * sx * b, h[1], h[2] + 0.004 * b)
    return p


def blink(t, times, dur=0.22):
    """Blink amount 0..1 for a list of blink start times."""
    v = 0.0
    for t0 in times:
        v = max(v, pulse(t, t0, t0 + dur, 0.35, 0.65))
    return v


def dir_angle(d):
    """0 = forward (-Y), +90 = character left (+X)."""
    return math.degrees(math.atan2(d[0], -d[1]))


def root_to_world(pt, p):
    """Root-space point -> world, for a pose p with root translation / yaw."""
    from mathutil import Rz, V
    return V(*p.root) + Rz(p.root_yaw) @ V(*pt)


def world_to_root(pt, p):
    """World point -> root space of pose p (use it to keep a foot planted while the root yaws)."""
    from mathutil import Rz, V
    return tuple(float(c) for c in (Rz(-p.root_yaw) @ (V(*pt) - V(*p.root))))


def hip_yaw_for(d, amount=1.0):
    """Pelvis yaw (deg) used to make the legs travel in direction d while the chest keeps facing."""
    a = dir_angle(d)
    sgn = 1.0 if a >= 0 else -1.0
    a = abs(a)
    table = [(0, 0), (45, 24), (90, 44), (135, 30), (180, 0)]
    v = kf([(x, y) for x, y in table], a)
    return sgn * v * amount


def gait(p, ph, T, duty, S_, d, hip_yaw=0.0, lift=0.09, bob=0.045, base_drop=0.030, sway=0.018,
         lean=3.0, arm_amp=22.0, elbow=(14.0, 14.0), run=0.0, width=0.075, hl=0.85, tl=0.45,
         pitch_sw=28.0, pelvis_yaw=5.0, chest_yaw=7.0, fist=0.35, head_stab=0.6, knee_out=0.12):
    """Fill pose p for gait phase ph in [0,1) (left foot contacts at ph = 0).

    T      cycle duration (s)            duty  stance fraction of the cycle
    S_     stance travel of the foot along d (m)  (= speed * duty * T)
    d      unit travel direction in root space (forward = (0,-1), left = (1,0))
    run    0 = walk, 1 = run (changes bob phase, adds flight and forward lean)
    """
    sx_of = {"l": 1.0, "r": -1.0}
    fwd = -d[1]                                  # 1 forward .. -1 backward
    yaw = math.radians(hip_yaw)
    cy, sy = math.cos(yaw), math.sin(yaw)
    c1 = math.cos(TAU * ph)
    # ---- pelvis ----
    bob_phase = lerp(0.04, duty * 0.5, run)
    z = -base_drop - 0.5 * bob * math.cos(2.0 * TAU * (ph - bob_phase))
    x = sway * math.cos(TAU * (ph - duty * 0.5)) * (1.0 - 0.4 * run)
    pyaw = hip_yaw - pelvis_yaw * c1 * (1.0 - 0.5 * run)
    proll = 2.6 * math.sin(TAU * (ph - duty * 0.5)) * (1.0 + 0.6 * run)
    p.set(pelvis=(x, 0.0, z), pelvis_rot=(lean * 0.45 + 2.0 * run, pyaw, proll))
    # ---- spine / head keep the chest facing forward ----
    cyaw = -hip_yaw + chest_yaw * c1 * (1.0 - 0.3 * run)
    p.set(spine=(lean * 0.55 + 3.0 * run, cyaw, -proll * 0.8),
          neck=(-lean * 0.45 - 2.0 * run, -chest_yaw * c1 * 0.45 * head_stab, 0.0),
          head=(-lean * 0.3 - 1.5 * run, -chest_yaw * c1 * 0.35 * head_stab, 0.0))
    # ---- feet ----
    for s, off in (("l", 0.0), ("r", 0.5)):
        sx = sx_of[s]
        phi = (ph + off) % 1.0
        if phi < duty:
            u = phi / duty
            along = S_ * (0.5 - u)
            fz = 0.0
            heel = smooth(0.52, 1.0, u) * hl
            toe_up = (1.0 - smooth(0.0, 0.2, u)) * tl * max(fwd, 0.0)
            pitch = 0.0
            tb = heel * 0.55
        else:
            u = (phi - duty) / (1.0 - duty)
            along = S_ * (-0.5 + smooth(0.0, 1.0, u))
            fz = lift * math.sin(math.pi * u ** 0.85) * (1.0 + 0.5 * run)
            heel = (1.0 - smooth(0.0, 0.4, u)) * hl
            toe_up = smooth(0.62, 1.0, u) * tl * max(fwd, 0.0)
            pitch = pitch_sw * math.sin(math.pi * min(u * 1.25, 1.0)) * (1.0 - 0.6 * u) * (1.0 + 0.5 * run) * (1.0 if fwd >= -0.3 else -0.4)
            tb = (1.0 - u) * 0.5
        bx, by = cy * (sx * width) - sy * 0.015, sy * (sx * width) + cy * 0.015
        fx = bx + d[0] * along
        fy = by + d[1] * along
        p["leg_" + s].update(foot=(fx, fy, fz), yaw=hip_yaw * 0.8 + sx * 5.0, pitch=pitch, roll=0.0,
                             heel_lift=heel, toe_lift=toe_up, toe_bend=tb,
                             pole=(cy * (sx * knee_out) - sy * -1.0, sy * (sx * knee_out) + cy * -1.0, 0.0))
    # ---- arms (FK swing, opposite to the legs) ----
    for s, off in (("l", 0.0), ("r", 0.5)):
        sx = sx_of[s]
        sw = -arm_amp * math.cos(TAU * (ph + off)) * (1.0 + 0.35 * run)       # + = forward
        bend = elbow[0] + elbow[1] * (0.5 + 0.5 * math.sin(math.radians(sw * 2.0))) + 55.0 * run
        r = math.radians(sw)
        dv = (sx * (0.13 + 0.05 * run), -math.sin(r), -math.cos(r))
        p["arm_" + s].update(mode="fk", fk=(dv, bend, sx * -8.0), wrist=(6.0, 0.0, sx * 25.0))
        p["fingers_" + s].update(curl=fist, thumb=fist * 0.9, thumb_opp=fist * 0.6)
    return p
