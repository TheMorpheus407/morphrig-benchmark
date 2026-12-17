"""Locomotion and idle clips: idles, gaits (walk/run/sprint), starts, stops, turns.

Conventions: metres, Z up, the character faces -Y, character left is +X.
Forward travel is (0, -1), left travel is (1, 0).  Rotations are (pitch, yaw, roll)
in degrees; yaw > 0 turns toward the character's left.
"""
import math

import skeleton_def as S
from clipdef import EASE, Clip, bell, kf, lerp, pulse, smooth
from clips_common import (TAU, add_breathing, blink, combat, dir_angle, gait, hip_yaw_for,
                          stand, world_to_root)
from pose import NS

# ---------------------------------------------------------------- idle_relaxed
c = Clip("idle_relaxed", 4.0, form="loop", notes="relaxed breathing, slow weight shift, blinks")
base = stand()
c.key(0.0, base, pelvis=(0.012, 0.0, -0.014), pelvis_rot=(0, 0, -1.2), spine=(1.5, 0, 1.0), head=(-1, 0, 0.5))
c.key(2.0, pelvis=(-0.012, 0.004, -0.018), pelvis_rot=(0, 0, 1.2), spine=(2.2, 0, -1.0), head=(-2, 3, -0.5))
c.key(4.0, pelvis=(0.012, 0.0, -0.014), pelvis_rot=(0, 0, -1.2), spine=(1.5, 0, 1.0), head=(-1, 0, 0.5))


def _idle_relaxed(t, p):
    add_breathing(p, t, 4.0, 1.0)
    b = blink(t, [1.1, 3.05])
    p.face.update(blink_l=b, blink_r=b, eye_l_yaw=0.12 * math.sin(TAU * t / 4.0), eye_r_yaw=0.12 * math.sin(TAU * t / 4.0),
                  lip_corner_l=0.12, lip_corner_r=0.12)


c.add_layer(_idle_relaxed)

# ---------------------------------------------------------------- idle_combat
c = Clip("idle_combat", 2.4, form="loop", notes="ready stance, free hands, breathing and small bounce")
base = combat()
c.key(0.0, base)
c.key(1.2, pelvis=(0.006, 0.012, -0.098), pelvis_rot=(4.5, -23, 0), spine=(10.0, 14, 0),
      arm_l=dict(hand=(0.205, -0.345, 1.188)), arm_r=dict(hand=(-0.268, -0.165, 1.088)))
c.key(2.4, base)


def _idle_combat(t, p):
    add_breathing(p, t, 2.4, 0.8)
    b = blink(t, [0.9])
    p.face.update(blink_l=b, blink_r=b, brow_down_l=0.35, brow_down_r=0.35, squint_l=0.15, squint_r=0.15,
                  lips_press=0.2)


c.add_layer(_idle_combat)

# ---------------------------------------------------------------- gaits
WALK_T, WALK_DUTY = 0.8, 0.56           # 150 cm/s nominal
RUN_T, RUN_DUTY = 20.0 / 30.0, 0.255         # 400 cm/s nominal
SPRINT_T, SPRINT_DUTY = 0.5, 0.24      # 650 cm/s nominal

WALK_KW = dict(base_drop=0.030, bob=0.045, lift=0.090, lean=3.0, arm_amp=22.0,
               elbow=(14.0, 14.0), fist=0.35, pitch_sw=28.0, sway=0.018)
RUN_KW = dict(run=1.0, base_drop=0.070, bob=0.090, lift=0.115, lean=7.0, arm_amp=30.0,
              elbow=(20.0, 18.0), fist=0.45, pitch_sw=34.0, sway=0.028, pelvis_yaw=7.0,
              chest_yaw=9.0, head_stab=0.5)
SPRINT_KW = dict(run=1.0, base_drop=0.100, bob=0.110, lift=0.150, lean=16.0, arm_amp=46.0,
                 elbow=(32.0, 26.0), fist=0.60, pitch_sw=42.0, sway=0.035, pelvis_yaw=9.0,
                 chest_yaw=11.0, head_stab=0.35, hl=0.95, tl=0.55)


def _swing_plane(p, d, amt=1.0):
    """Tilt the arm swing plane toward the travel direction d (keeps the arms at the sides)."""
    a = dir_angle(d)
    if abs(a) > 90.0:                    # travelling backwards: the swing plane is unchanged
        a -= 180.0
    a = math.radians(a * amt)
    ca, sa = math.cos(a), math.sin(a)
    for s in ("l", "r"):
        arm = p["arm_" + s]
        if arm.mode != "fk" or arm.fk is None:
            continue
        v = arm.fk[0]
        arm.fk = ((v[0] + v[1] * sa, v[1] * ca, v[2]), arm.fk[1], arm.fk[2])


def _gait_clip(cid, d, notes, speed, T, duty, kw, arm_plane=0.0, hip_amt=1.0,
               face=None, extra=None):
    """Author a directional gait loop: gait() drives the body, the layer adds character."""
    S_ = (speed / 100.0) * duty * T
    c = Clip(cid, T, form="loop", speed=speed, direction=d, notes=notes)

    def fn(t, p):
        ph = (t / T) % 1.0
        p.set(**stand().copy())
        gait(p, ph, T, duty, S_, d, hip_yaw=hip_yaw_for(d, hip_amt), **kw)
        if arm_plane:
            _swing_plane(p, d, arm_plane)
        if extra:
            extra(t, p, ph)
        if face is not None:
            if callable(face):
                face(t, p)
            else:
                p.face.update(face)

    c.key(0.0, stand())
    c.add_layer(fn)
    c.event("FootContactL", 0.0)
    c.event("FootContactR", 0.5 * T)
    return c.finish()


def _walk_face(blinks):
    def fn(t, p):
        b = blink(t, blinks)
        p.face.update(blink_l=b, blink_r=b, brow_down_l=0.14, brow_down_r=0.14,
                      lips_press=0.10, eye_l_yaw=-0.05, eye_r_yaw=-0.05)
    return fn


def _run_face(blinks):
    def fn(t, p):
        b = blink(t, blinks)
        p.face.update(blink_l=b, blink_r=b, brow_down_l=0.32, brow_down_r=0.32,
                      squint_l=0.18, squint_r=0.18, lips_press=0.24,
                      eye_l_yaw=-0.10, eye_r_yaw=-0.10, eye_l_pitch=-0.06, eye_r_pitch=-0.06)
    return fn


def _walk(d, cid, notes, speed, T, duty, kw, **kw2):
    return _gait_clip(cid, d, notes, speed, T, duty, kw, **kw2)


def _run(d, cid, notes, speed, T, duty, kw, **kw2):
    return _gait_clip(cid, d, notes, speed, T, duty, kw, **kw2)

# ---- walks ----------------------------------------------------------------
_walk((0.0, -1.0), "walk_f", "walk forward, 150 cm/s, 0.8 s cycle", 150.0, WALK_T, WALK_DUTY,
      WALK_KW, face=_walk_face([0.16, 0.52]))
_walk((0.7071, -0.7071), "walk_fl", "walk forward-left diagonal, 140 cm/s", 140.0, WALK_T, WALK_DUTY,
      dict(WALK_KW, base_drop=0.035), arm_plane=0.75, face=_walk_face([0.22, 0.58]))
_walk((1.0, 0.0), "walk_l", "left strafe walk, 130 cm/s, pelvis turned, chest forward", 130.0,
      WALK_T, WALK_DUTY, dict(WALK_KW, base_drop=0.045), arm_plane=1.0, face=_walk_face([0.22, 0.58]))
_walk((0.7071, 0.7071), "walk_bl", "walk back-left diagonal, 125 cm/s", 125.0, WALK_T, WALK_DUTY,
      dict(WALK_KW, base_drop=0.045), arm_plane=0.75, face=_walk_face([0.22, 0.58]))
_walk((0.0, 1.0), "walk_b", "walk backward, 120 cm/s, weight back", 120.0, WALK_T, WALK_DUTY,
      dict(WALK_KW, base_drop=0.045, lean=-5.0, arm_amp=16.0), face=_walk_face([0.22, 0.58]))
_walk((-0.7071, 0.7071), "walk_br", "walk back-right diagonal, 125 cm/s", 125.0, WALK_T, WALK_DUTY,
      dict(WALK_KW, base_drop=0.045), arm_plane=0.75, face=_walk_face([0.22, 0.58]))
_walk((-1.0, 0.0), "walk_r", "right strafe walk, 130 cm/s, pelvis turned, chest forward", 130.0,
      WALK_T, WALK_DUTY, dict(WALK_KW, base_drop=0.045), arm_plane=1.0, face=_walk_face([0.22, 0.58]))
_walk((-0.7071, -0.7071), "walk_fr", "walk forward-right diagonal, 140 cm/s", 140.0, WALK_T,
      WALK_DUTY, dict(WALK_KW, base_drop=0.035), arm_plane=0.75, face=_walk_face([0.22, 0.58]))

# ---- runs -----------------------------------------------------------------
_run((0.0, -1.0), "run_f", "run forward, 400 cm/s, flight phase, deep knee drive", 400.0,
     RUN_T, RUN_DUTY, RUN_KW, face=_run_face([0.14, 0.38]))
_run((0.7071, -0.7071), "run_fl", "run forward-left diagonal, 380 cm/s", 380.0, RUN_T, RUN_DUTY,
     RUN_KW, arm_plane=0.75, hip_amt=0.9, face=_run_face([0.14, 0.38]))
_run((1.0, 0.0), "run_l", "left strafe run, 360 cm/s", 360.0, RUN_T, RUN_DUTY, RUN_KW,
     arm_plane=1.0, hip_amt=0.85, face=_run_face([0.14, 0.38]))
_run((0.7071, 0.7071), "run_bl", "run back-left diagonal, 347 cm/s", 347.0, RUN_T, RUN_DUTY,
     RUN_KW, arm_plane=0.75, hip_amt=0.9, face=_run_face([0.14, 0.38]))
_run((0.0, 1.0), "run_b", "run backward, 320 cm/s, torso back, driving arms", 320.0, RUN_T, RUN_DUTY,
     dict(RUN_KW, lean=-6.0, arm_amp=26.0), face=_run_face([0.14, 0.38]))
_run((-0.7071, 0.7071), "run_br", "run back-right diagonal, 347 cm/s", 347.0, RUN_T, RUN_DUTY,
     RUN_KW, arm_plane=0.75, hip_amt=0.9, face=_run_face([0.14, 0.38]))
_run((-1.0, 0.0), "run_r", "right strafe run, 360 cm/s", 360.0, RUN_T, RUN_DUTY, RUN_KW,
     arm_plane=1.0, hip_amt=0.85, face=_run_face([0.14, 0.38]))
_run((-0.7071, -0.7071), "run_fr", "run forward-right diagonal, 380 cm/s", 380.0, RUN_T, RUN_DUTY,
     RUN_KW, arm_plane=0.75, hip_amt=0.9, face=_run_face([0.14, 0.38]))


# ---------------------------------------------------------------- turns and pivots
def _wpath(t, pts):
    """World-space path: pts = [(t, v0, v1, ...), ...] -> interpolated values."""
    if t <= pts[0][0]:
        return list(pts[0][1:])
    for a, b in zip(pts, pts[1:]):
        if a[0] <= t <= b[0]:
            u = smooth(a[0], b[0], t)
            return [x + (y - x) * u for x, y in zip(a[1:], b[1:])]
    return list(pts[-1][1:])


def _smooth_legs(clip, t, p):
    """Interpolate the leg targets of the bracketing keys.

    pose.blend() cannot interpolate leg targets (it lerps dicts with a step at
    t = 0.5), so key-based clips have their feet interpolated here instead.
    """
    ks = clip.keys
    for (t0, p0, _), (t1, p1, e1) in zip(ks, ks[1:]):
        if t0 <= t <= t1:
            u = EASE[e1]((t - t0) / max(t1 - t0, 1e-9))
            for s in ("l", "r"):
                a = p0["leg_" + s]
                b = p1["leg_" + s]
                # copy first: blend() hands out the key's own leg dict
                leg = NS(dict(p["leg_" + s]))
                leg.update(
                    foot=tuple(x + (y - x) * u for x, y in zip(a.foot, b.foot)),
                    heel_lift=a.heel_lift + (b.heel_lift - a.heel_lift) * u,
                    toe_lift=a.toe_lift + (b.toe_lift - a.toe_lift) * u,
                    toe_bend=a.toe_bend + (b.toe_bend - a.toe_bend) * u,
                    yaw=a.yaw + (b.yaw - a.yaw) * u,
                    pitch=a.pitch + (b.pitch - a.pitch) * u,
                    roll=a.roll + (b.roll - a.roll) * u)
                p["leg_" + s] = leg
            break


def _clip_layer(clip, extra=None):
    """Procedural layer: smooth leg targets plus an optional extra pass."""
    def fn(t, p):
        _smooth_legs(clip, t, p)
        if extra is not None:
            extra(t, p)
    return fn


def _yaw_clip(cid, notes, dur, yaw_deg, feet, foot_yaw, pelvis, arms,
              yaw_win=(0.10, 0.78), lean=0.0, spine_lag=0.22, face_fn=None, events=()):
    """Turn / pivot clip.

    The feet are authored in WORLD space so a planted foot really stays planted
    while the root yaws; world points are mapped into root space with
    world_to_root().  root_yaw carries the turn for the game controller.
    """
    from mathutil import Rz, V

    c = Clip(cid, dur, form="one_shot", notes=notes)

    def fn(t, p):
        yaw = yaw_deg * smooth(yaw_win[0], yaw_win[1], t / dur)
        p.set(root_yaw=yaw)
        Rinv = Rz(-yaw)                      # Rz() takes degrees
        for s, sx in (("l", 1.0), ("r", -1.0)):
            wx, wy, wz, heel = _wpath(t, feet[s])
            rx, ry, rz = world_to_root((wx, wy, wz), p)
            pole = Rinv @ V(sx * 0.16, -1.0, 0.0)
            p["leg_" + s].update(foot=(rx, ry, rz), yaw=_wpath(t, foot_yaw[s])[0],
                                 heel_lift=heel, toe_lift=0.0, toe_bend=0.0,
                                 pole=(float(pole[0]), float(pole[1]), float(pole[2])))
        wx, wy, wz = _wpath(t, pelvis)
        off = Rinv @ V(wx, wy, 0.0)
        p.set(pelvis=(float(off[0]), float(off[1]), wz),
              pelvis_rot=(0.0, 0.0, 0.0),
              spine=(lean, -spine_lag * yaw, 0.0),
              neck=(0.0, -0.25 * yaw, 0.0), head=(0.0, -0.2 * yaw, 0.0))
        for s, sx in (("l", 1.0), ("r", -1.0)):
            hx, hy, hz = _wpath(t, arms[s])
            # arm targets live in chest space so they follow the torso through the turn
            p["arm_" + s].update(space="chest",
                                 hand=(hx, hy, hz),
                                 pole=(sx * 0.5, 0.8, -0.3))
        if face_fn:
            face_fn(t, p)

    c.key(0.0, stand())
    c.add_layer(fn)
    c.key(dur)
    for name, te in events:
        c.event(name, te)

    def world_check(t, p, sol):
        """Distance (m) of the solved pelvis from its authored world path (tools/check_clips.py)."""
        from mathutil import V
        wx, wy, wz = _wpath(t, pelvis)
        # the bone's rest offset is carried round by the root yaw, the authored path is not
        d = sol.W["pelvis"][:3, 3] - sol.frames["root"][1] @ V(*S.PELVIS) - V(wx, wy, wz)
        return math.sqrt(float(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]))

    c.world_check = world_check
    return c


def _turn_face(t, p):
    b = blink(t, [0.45])
    p.face.update(blink_l=b, blink_r=b, brow_down_l=0.22, brow_down_r=0.22,
                  lips_press=0.15, eye_l_yaw=-0.12, eye_r_yaw=-0.12)


# ---- turn_l90: pivot on the right foot, left foot steps around ----------------
_turn_feet_l = [(0.00, 0.100, 0.015, 0.000, 0.00), (0.08, 0.100, 0.020, 0.030, 0.20),
                (0.28, 0.135, 0.075, 0.085, 0.45), (0.46, 0.120, 0.130, 0.000, 0.20),
                (0.80, 0.120, 0.130, 0.000, 0.00)]
_turn_feet_r = [(0.00, -0.100, 0.015, 0.000, 0.00), (0.46, -0.100, 0.015, 0.000, 0.28),
                (0.58, -0.090, 0.000, 0.080, 0.50), (0.72, 0.040, -0.085, 0.000, 0.15),
                (0.80, 0.040, -0.085, 0.000, 0.00)]
_turn_arms_l = [(0.00, 0.245, 0.035, 0.935), (0.22, 0.250, 0.130, 1.030),
                (0.50, 0.235, 0.160, 0.990), (0.80, 0.240, 0.130, 0.940)]
_turn_arms_r = [(0.00, -0.245, 0.035, 0.935), (0.25, -0.215, -0.030, 1.000),
                (0.60, -0.225, -0.055, 1.010), (0.80, -0.240, -0.020, 0.940)]
_turn_pelvis = [(0.00, 0.000, 0.000, -0.025), (0.16, -0.030, 0.005, -0.050),
                (0.45, -0.055, 0.010, -0.068), (0.65, -0.010, 0.045, -0.055),
                (0.80, 0.015, 0.020, -0.030)]

c = _yaw_clip("turn_l90", "turn left 90 deg: pivot on the right foot, left foot steps around",
               0.8, 90.0, {"l": _turn_feet_l, "r": _turn_feet_r},
               {"l": [(0.00, 6.0), (0.46, 4.0), (0.80, 4.0)],
                "r": [(0.00, -6.0), (0.46, -6.0), (0.72, -4.0), (0.80, -4.0)]},
               _turn_pelvis, {"l": _turn_arms_l, "r": _turn_arms_r},
               lean=4.0, face_fn=_turn_face,
               events=(("FootContactL", 0.46), ("FootContactR", 0.72)))

# ---- turn_r90: mirror of turn_l90 --------------------------------------------
c = _yaw_clip("turn_r90", "turn right 90 deg: pivot on the left foot, right foot steps around",
               0.8, -90.0,
               {"l": [(t, -x, y, z, h) for (t, x, y, z, h) in _turn_feet_r],
                "r": [(t, -x, y, z, h) for (t, x, y, z, h) in _turn_feet_l]},
               {"l": [(0.00, 6.0), (0.46, 6.0), (0.72, 4.0), (0.80, 4.0)],
                "r": [(0.00, -6.0), (0.46, -4.0), (0.80, -4.0)]},
               [(t, -x, y, z) for (t, x, y, z) in _turn_pelvis],
               {"l": [(t, -x, y, z) for (t, x, y, z) in _turn_arms_r],
                "r": [(t, -x, y, z) for (t, x, y, z) in _turn_arms_l]},
               lean=4.0, face_fn=_turn_face,
               events=(("FootContactR", 0.46), ("FootContactL", 0.72)))

# ---- pivot_l180: two-step 180 deg change of travel direction -----------------
_piv_feet_l = [(0.00, 0.100, 0.015, 0.000, 0.00), (0.18, 0.100, 0.020, 0.020, 0.20),
               (0.40, 0.140, 0.100, 0.090, 0.45), (0.62, -0.030, 0.150, 0.000, 0.15),
               (1.00, -0.030, 0.150, 0.000, 0.00)]
_piv_feet_r = [(0.00, -0.100, 0.015, 0.000, 0.00), (0.62, -0.100, 0.015, 0.000, 0.30),
               (0.74, -0.060, 0.010, 0.080, 0.50), (0.88, 0.090, 0.120, 0.000, 0.15),
               (1.00, 0.090, 0.120, 0.000, 0.00)]
_piv_arms_l = [(0.00, 0.245, 0.035, 0.935), (0.30, 0.260, 0.150, 1.060),
               (0.70, 0.235, 0.140, 1.010), (1.00, 0.240, 0.120, 0.950)]
_piv_arms_r = [(0.00, -0.245, 0.035, 0.935), (0.30, -0.235, -0.060, 0.990),
               (0.70, -0.250, -0.090, 1.020), (1.00, -0.240, -0.060, 0.960)]
_piv_pelvis = [(0.00, 0.000, 0.000, -0.025), (0.18, -0.020, 0.000, -0.050),
               (0.45, -0.060, 0.005, -0.070), (0.70, -0.030, 0.060, -0.055),
               (1.00, 0.030, 0.130, -0.030)]

c = _yaw_clip("pivot_l180", "180 deg pivot left: right foot spins on the ball, left foot steps around",
               1.0, 180.0, {"l": _piv_feet_l, "r": _piv_feet_r},
               {"l": [(0.00, 6.0), (0.62, -2.0), (1.00, -2.0)],
                "r": [(0.00, -6.0), (0.62, -6.0), (0.88, 3.0), (1.00, 3.0)]},
               _piv_pelvis, {"l": _piv_arms_l, "r": _piv_arms_r},
               yaw_win=(0.12, 0.80), lean=6.0, spine_lag=0.18, face_fn=_turn_face,
               events=(("FootContactL", 0.62), ("FootContactR", 0.88)))

# ---- pivot_r180: mirror ------------------------------------------------------
c = _yaw_clip("pivot_r180", "180 deg pivot right: left foot spins on the ball, right foot steps around",
               1.0, -180.0,
               {"l": [(t, -x, y, z, h) for (t, x, y, z, h) in _piv_feet_r],
                "r": [(t, -x, y, z, h) for (t, x, y, z, h) in _piv_feet_l]},
               {"l": [(0.00, 6.0), (0.62, 6.0), (0.88, -3.0), (1.00, -3.0)],
                "r": [(0.00, -6.0), (0.62, 2.0), (1.00, 2.0)]},
               [(t, -x, y, z) for (t, x, y, z) in _piv_pelvis],
               {"l": [(t, -x, y, z) for (t, x, y, z) in _piv_arms_r],
                "r": [(t, -x, y, z) for (t, x, y, z) in _piv_arms_l]},
               yaw_win=(0.12, 0.80), lean=6.0, spine_lag=0.18, face_fn=_turn_face,
               events=(("FootContactR", 0.62), ("FootContactL", 0.88)))


# ---------------------------------------------------------------- sprint
def _sprint_extra(t, p, ph):
    """Full-effort sprint: head down and forward, hard drive, panting face."""
    p.set(neck=(3.0, 0.0, 0.0), head=(4.0, 0.0, 0.0))
    b = blink(t, [0.08, 0.26])
    p.face.update(blink_l=b, blink_r=b, brow_down_l=0.45, brow_down_r=0.45,
                  squint_l=0.30, squint_r=0.30, lips_press=0.35, jaw_open=0.14,
                  eye_l_pitch=-0.10, eye_r_pitch=-0.10)


c = _gait_clip("sprint_f", (0.0, -1.0),
                      "full-effort sprint, 650 cm/s, long stride, deep forward lean, hard arm drive",
                      650.0, SPRINT_T, SPRINT_DUTY, SPRINT_KW, extra=_sprint_extra)

# ---------------------------------------------------------------- start / stop
def _travel_base(**kw):
    """Neutral travelling base for the start / stop clips."""
    p = stand()
    p.set(pelvis=(0.0, 0.0, -0.022), pelvis_rot=(0, 0, 0), spine=(2.0, 0, 0),
          neck=(0, 0, 0), head=(0, 0, 0),
          arm_l=dict(hand=(0.245, 0.035, 0.935), pole=(0.5, 0.8, -0.3), wrist=(4, 0, 20)),
          arm_r=dict(hand=(-0.245, 0.035, 0.935), pole=(-0.5, 0.8, -0.3), wrist=(4, 0, 20)),
          leg_l=dict(foot=(0.100, 0.015, 0.0), yaw=6.0, heel_lift=0.0, toe_lift=0.0,
                     pole=(0.14, -1, 0)),
          leg_r=dict(foot=(-0.100, 0.015, 0.0), yaw=-6.0, heel_lift=0.0, toe_lift=0.0,
                     pole=(-0.14, -1, 0)))
    if kw:
        p.set(**kw)
    return p


def _travel_face(t, p, kind):
    b = blink(t, [0.30, 0.62] if kind == "start" else [0.22, 0.58])
    p.face.update(blink_l=b, blink_r=b,
                  brow_down_l=0.20 if kind == "start" else 0.28,
                  brow_down_r=0.20 if kind == "start" else 0.28,
                  lips_press=0.18, jaw_open=0.05)


# ---- start_f: load, push off, first steps into a forward travel -------------
c = Clip("start_f", 0.9, form="one_shot",
         notes="accelerate from stand into forward travel: load, push off, three steps")
c.key(0.00, _travel_base())
c.key(0.11, pelvis=(0.014, 0.0, -0.055), pelvis_rot=(2.0, 0, 0), spine=(9.0, 0, 0),
      arm_l=dict(hand=(0.245, 0.010, 0.945)), arm_r=dict(hand=(-0.250, 0.075, 0.925)),
      leg_l=dict(foot=(0.100, 0.020, 0.0), toe_lift=0.10), leg_r=dict(foot=(-0.100, 0.030, 0.0), heel_lift=0.30))
c.key(0.24, pelvis=(0.016, 0.0, -0.048), pelvis_rot=(3.0, 0, 0), spine=(12.0, 0, 0),
      arm_l=dict(hand=(0.250, 0.095, 0.930)), arm_r=dict(hand=(-0.240, -0.010, 0.955)),
      leg_l=dict(foot=(0.100, 0.000, 0.040), toe_lift=0.25, heel_lift=0.0),
      leg_r=dict(foot=(-0.100, 0.060, 0.0), heel_lift=0.50))
c.key(0.38, pelvis=(-0.014, 0.0, -0.046), pelvis_rot=(3.5, 0, 0), spine=(13.0, 0, 0),
      arm_l=dict(hand=(0.245, 0.115, 0.930)), arm_r=dict(hand=(-0.240, -0.045, 0.960)),
      leg_l=dict(foot=(0.100, -0.200, 0.0), toe_lift=0.40, heel_lift=0.0),
      leg_r=dict(foot=(-0.100, 0.130, 0.030), toe_lift=0.15, heel_lift=0.0))
c.key(0.50, pelvis=(-0.010, 0.0, -0.044), pelvis_rot=(3.5, 0, 0), spine=(12.0, 0, 0),
      arm_l=dict(hand=(0.235, 0.070, 0.940)), arm_r=dict(hand=(-0.250, 0.070, 0.930)),
      leg_l=dict(foot=(0.100, -0.170, 0.0), toe_lift=0.12, heel_lift=0.0),
      leg_r=dict(foot=(-0.100, 0.060, 0.045), toe_lift=0.25, heel_lift=0.0))
c.key(0.64, pelvis=(0.012, 0.0, -0.044), pelvis_rot=(3.5, 0, 0), spine=(12.0, 0, 0),
      arm_l=dict(hand=(0.230, 0.020, 0.945)), arm_r=dict(hand=(-0.250, 0.095, 0.925)),
      leg_l=dict(foot=(0.100, -0.120, 0.0), toe_lift=0.0, heel_lift=0.30),
      leg_r=dict(foot=(-0.100, -0.130, 0.0), toe_lift=0.40, heel_lift=0.0))
c.key(0.78, pelvis=(0.008, 0.0, -0.042), pelvis_rot=(3.5, 0, 0), spine=(11.0, 0, 0),
      arm_l=dict(hand=(0.245, 0.090, 0.930)), arm_r=dict(hand=(-0.235, 0.040, 0.940)),
      leg_l=dict(foot=(0.100, -0.060, 0.035), toe_lift=0.25, heel_lift=0.0),
      leg_r=dict(foot=(-0.100, -0.100, 0.0), toe_lift=0.12, heel_lift=0.0))
c.key(0.90, pelvis=(-0.006, 0.0, -0.040), pelvis_rot=(3.5, 0, 0), spine=(11.0, 0, 0),
      arm_l=dict(hand=(0.240, 0.105, 0.930)), arm_r=dict(hand=(-0.240, -0.020, 0.955)),
      leg_l=dict(foot=(0.100, -0.230, 0.0), toe_lift=0.40, heel_lift=0.0),
      leg_r=dict(foot=(-0.100, -0.040, 0.030), toe_lift=0.20, heel_lift=0.0))


def _start_layer(t, p):
    _travel_face(t, p, "start")


c.event("FootContactL", 0.38)
c.event("FootContactR", 0.64)
c.add_layer(_clip_layer(c, _start_layer))

# ---- stop_f: brake, short step, gather into a planted stance ----------------
c = Clip("stop_f", 0.8, form="one_shot",
         notes="brake from forward travel into a planted stance: brake step, gather, settle")
c.key(0.00, _travel_base(pelvis=(0.0, 0.0, -0.044), pelvis_rot=(4.0, 0, 0), spine=(11.0, 0, 0),
                         arm_l=dict(hand=(0.235, -0.075, 0.960)), arm_r=dict(hand=(-0.245, 0.080, 0.930)),
                         leg_l=dict(foot=(0.100, -0.260, 0.0), toe_lift=0.30),
                         leg_r=dict(foot=(-0.100, 0.240, 0.0), heel_lift=0.15)))
c.key(0.13, pelvis=(0.008, 0.0, -0.052), pelvis_rot=(5.0, 0, 0), spine=(13.0, 0, 0),
      arm_l=dict(hand=(0.240, -0.020, 0.950)), arm_r=dict(hand=(-0.250, 0.100, 0.925)),
      leg_l=dict(foot=(0.100, -0.175, 0.0), toe_lift=0.12),
      leg_r=dict(foot=(-0.100, 0.205, 0.045), toe_lift=0.25, heel_lift=0.0))
c.key(0.27, pelvis=(-0.006, 0.0, -0.050), pelvis_rot=(5.0, 0, 0), spine=(12.0, 0, 0),
      arm_l=dict(hand=(0.245, 0.055, 0.940)), arm_r=dict(hand=(-0.245, -0.010, 0.950)),
      leg_l=dict(foot=(0.100, -0.055, 0.0), toe_lift=0.10, heel_lift=0.0),
      leg_r=dict(foot=(-0.100, -0.020, 0.0), toe_lift=0.35, heel_lift=0.0))
c.key(0.41, pelvis=(0.008, 0.0, -0.046), pelvis_rot=(4.0, 0, 0), spine=(9.0, 0, 0),
      arm_l=dict(hand=(0.250, 0.105, 0.930)), arm_r=dict(hand=(-0.245, 0.045, 0.940)),
      leg_l=dict(foot=(0.100, 0.015, 0.050), toe_lift=0.25, heel_lift=0.0),
      leg_r=dict(foot=(-0.100, 0.010, 0.0), toe_lift=0.12, heel_lift=0.0))
c.key(0.55, pelvis=(-0.004, 0.0, -0.040), pelvis_rot=(3.0, 0, 0), spine=(6.0, 0, 0),
      arm_l=dict(hand=(0.248, 0.090, 0.932)), arm_r=dict(hand=(-0.248, 0.010, 0.948)),
      leg_l=dict(foot=(0.100, 0.090, 0.0), toe_lift=0.35, heel_lift=0.0),
      leg_r=dict(foot=(-0.100, 0.045, 0.0), toe_lift=0.10, heel_lift=0.0))
c.key(0.70, pelvis=(0.0, 0.0, -0.026), pelvis_rot=(1.0, 0, 0), spine=(3.0, 0, 0),
      arm_l=dict(hand=(0.247, 0.055, 0.934)), arm_r=dict(hand=(-0.247, 0.030, 0.940)),
      leg_l=dict(foot=(0.100, 0.105, 0.0), toe_lift=0.12, heel_lift=0.0),
      leg_r=dict(foot=(-0.100, 0.040, 0.0), toe_lift=0.05, heel_lift=0.0))
c.key(0.80, pelvis=(0.0, 0.0, -0.022), pelvis_rot=(0.0, 0, 0), spine=(2.0, 0, 0),
      arm_l=dict(hand=(0.245, 0.035, 0.935)), arm_r=dict(hand=(-0.245, 0.035, 0.935)),
      leg_l=dict(foot=(0.100, 0.110, 0.0), toe_lift=0.0, heel_lift=0.0),
      leg_r=dict(foot=(-0.100, 0.040, 0.0), toe_lift=0.0, heel_lift=0.0))


def _stop_layer(t, p):
    _travel_face(t, p, "stop")


c.event("FootContactR", 0.27)
c.event("FootContactL", 0.55)
c.add_layer(_clip_layer(c, _stop_layer))

# ---------------------------------------------------------------- idle_wounded
c = Clip("idle_wounded", 3.2, form="loop",
         notes="injured but alert: weight on the right leg, left side guarded, pained face, shallow breath")
base = stand()
base.set(pelvis=(0.020, -0.010, -0.060), pelvis_rot=(2.0, -6.0, -4.0), spine=(9.0, 5.0, -3.0),
          neck=(-4.0, 6.0, -2.0), head=(-3.0, 8.0, -3.0),
          look=(-0.35, -2.2, 1.45), look_w=0.35,
          arm_l=dict(hand=(0.135, -0.045, 1.115), pole=(0.85, -0.15, -0.55), wrist=(-25, 0, 30)),
          arm_r=dict(hand=(-0.268, 0.045, 0.918), pole=(-0.62, 0.72, -0.40), wrist=(6, 0, -14)),
          leg_l=dict(foot=(0.135, -0.115, 0.0), yaw=14.0, pole=(0.30, -1, 0)),
          leg_r=dict(foot=(-0.110, 0.020, 0.0), yaw=-12.0, pole=(-0.16, -1, 0)),
          fingers_l=dict(curl=0.30, thumb=0.30, thumb_opp=0.25),
          fingers_r=dict(curl=0.35, thumb=0.25, thumb_opp=0.20))
c.key(0.00, base)
c.key(1.60, pelvis=(0.030, -0.016, -0.072), pelvis_rot=(3.0, -8.0, -6.0), spine=(11.0, 7.0, -5.0),
      neck=(-5.0, 8.0, -3.0), head=(-4.0, 10.0, -4.0),
      look=(-0.30, -2.1, 1.45), look_w=0.42,
      arm_l=dict(hand=(0.128, -0.055, 1.105)), arm_r=dict(hand=(-0.272, 0.055, 0.912)),
      leg_l=dict(foot=(0.140, -0.125, 0.0)), leg_r=dict(foot=(-0.115, 0.030, 0.0)))
c.key(3.20, base)


def _idle_wounded(t, p):
    add_breathing(p, t, 3.2, 0.45)
    b = blink(t, [1.25, 2.45])
    p.face.update(blink_l=b, blink_r=b, squint_l=0.75, squint_r=0.75,
                  brow_down_l=0.55, brow_down_r=0.55, brow_inner_up_l=0.40, brow_inner_up_r=0.40,
                  lip_corner_l=-0.45, lip_corner_r=-0.45, lips_press=0.40, jaw_open=0.10,
                  cheek_raise_l=0.35, cheek_raise_r=0.35)


c.add_layer(_clip_layer(c, _idle_wounded))
