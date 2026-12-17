"""Combat clips for the MorphRig Operative: melee slashes, wrist-emitter fire,
reload, casts and hit reactions.

Authoring conventions (see CLIP_AUTHORING.md): metres, Z up, the character
faces -Y, character left is +X.  Authoring rotations are (pitch, yaw, roll)
degrees.  The blade lives on the right forearm, the wrist emitter fires along
the right forearm axis and the power cell is docked in the right forearm.

Arms are authored with _arm_dirs, which takes the upper-arm direction u and
the forearm direction v (both root space) and places the IK wrist target at
shoulder + L1*u + L2*v.  The elbow then lands exactly where those directions
say, the blade always points along the forearm and every target stays inside
the 0.535 m arm reach by construction.

Hand orientation is authored with _hand_wrist (wrist euler) rather than the
arm rot field: the right hand rot frame is left handed, so pose.normalize_pose
turns it into a mirrored hand.  _hand_wrist solves the wrist euler that
produces the wanted finger / palm directions instead.
"""
import math

import numpy as np

import clips_locomotion  # noqa: F401  -- registers idle_combat before it is used here
import pose as PS
from clipdef import CLIPS, Clip
from clips_common import combat

L1 = 0.280                 # shoulder -> elbow
L2 = 0.255                 # elbow -> wrist
BLADE_REACH = 0.51         # elbow -> blade tip with the blade fully extended

# ---------------------------------------------------------------- helpers


def _n(v):
    """Normalise a 3-vector."""
    n = math.sqrt(float(sum(float(c) * float(c) for c in v)))
    return tuple(float(c) / n for c in v) if n > 1e-9 else (0.0, 0.0, 0.0)


def _arm_dirs(pose, side, u, v, flex=14.0, dev=0.0, twist=0.0):
    """Aim one arm with an upper-arm direction and a forearm direction (root space).

    The wrist target is placed at shoulder + L1*u + L2*v so it is always inside
    the arm's reach; the IK pole is chosen so the elbow sits at shoulder + L1*u.
    """
    sol = PS.solve(pose)
    sh = sol.P["upperarm_" + side]
    u = _n(u)
    v = _n(v)
    w = tuple(float(sh[i]) + L1 * u[i] + L2 * v[i] for i in range(3))
    d = _n(tuple(w[i] - float(sh[i]) for i in range(3)))
    k = sum(u[i] * d[i] for i in range(3))
    pole = _n(tuple(u[i] - k * d[i] for i in range(3)))
    pose.set(**{"arm_" + side: dict(mode="ik", hand=w, space="root", pole=pole,
                                    wrist=(flex, dev, twist), rot=None)})
    return pose


def _hand_wrist(pose, side, fingers, palm_normal):
    """Aim one hand: the fingers point along fingers, the palm faces palm_normal.

    The wrist euler is solved from the wanted hand frame, so the arm target has
    to be set already (the forearm orientation decides the wrist angle).
    """
    sol = PS.solve(pose)
    dl = sol.D["lowerarm_" + side]
    rr = PS.REST_ROT["hand_" + side]
    m1 = _n(fingers)
    m2 = _n(tuple(-c for c in palm_normal))            # the dorsal side of the hand
    m0 = _n((m1[1] * m2[2] - m1[2] * m2[1], m1[2] * m2[0] - m1[0] * m2[2], m1[0] * m2[1] - m1[1] * m2[0]))
    hand = np.array([[m0[0], m1[0], m2[0]], [m0[1], m1[1], m2[1]], [m0[2], m1[2], m2[2]]])
    r = rr.T @ dl.T @ hand
    dev = math.asin(max(-1.0, min(1.0, float(r[1][0]))))
    twist = math.atan2(-float(r[2][0]), float(r[0][0]))
    flex = math.atan2(float(r[1][2]), float(r[1][1]))
    sx = 1.0 if side == "l" else -1.0
    pose.set(**{"arm_" + side: dict(wrist=(math.degrees(flex), math.degrees(-sx * dev),
                                            math.degrees(twist)))})
    return pose


def _perp(v, axis):
    """Component of v perpendicular to axis."""
    a = _n(axis)
    v = _n(v)
    k = sum(v[i] * a[i] for i in range(3))
    return _n(tuple(v[i] - k * a[i] for i in range(3)))


def _pose(torso=None, arms=None, blade=None, face=None, fingers=None, hand_dir=None, base=None):
    """Build a combat pose: torso overrides, per-arm (u, v[, flex]) directions, blade, face."""
    p = (base if base is not None else combat()).copy()
    if torso:
        p.set(**torso)
    if arms:
        for side, dirs in arms.items():
            flex = dirs[2] if len(dirs) > 2 else 14.0
            _arm_dirs(p, side, dirs[0], dirs[1], flex)
    if hand_dir:
        for side, (fdir, palm) in hand_dir.items():
            _hand_wrist(p, side, fdir, palm)
    if blade is not None:
        p.blade = float(blade)
    if fingers:
        for side, f in fingers.items():
            p["fingers_" + side].update(f)
    if face:
        p.face.update(face)
    return p


# base guard directions of the ready stance (root space)
R_GUARD = ((-0.632, 0.295, -0.717), (0.432, -0.872, -0.231))
L_GUARD = ((0.635, -0.164, -0.755), (-0.542, -0.821, 0.178))

FOCUS = dict(brow_down_l=0.45, brow_down_r=0.45, squint_l=0.25, squint_r=0.25,
             lips_press=0.35, jaw_open=0.0)
FURY = dict(brow_down_l=0.95, brow_down_r=0.95, squint_l=0.5, squint_r=0.5,
            lips_press=0.15, jaw_open=0.35)
GRIP = dict(curl=0.85, thumb=0.55, thumb_opp=0.6)

# ---------------------------------------------------------------- melee_1
# Diagonal forearm-blade slash: the blade is cocked high on the right, then cut
# down across the body to the low left while the hips uncoil into it.

c = Clip("melee_1", 0.95, form="one_shot",
         notes="diagonal forearm-blade slash, high right to low left, hips uncoil into it")

c.key(0.00, _pose(arms={"r": R_GUARD, "l": L_GUARD}, blade=0.0,
                  fingers={"r": dict(curl=0.55, thumb=0.4, thumb_opp=0.35)},
                  face=FOCUS))
# the blade snaps out, the arm starts to travel up and back
c.key(0.12, _pose(torso=dict(pelvis=(-0.015, 0.015, -0.085), pelvis_rot=(4.5, -30.0, 0.0),
                              spine=(8.0, 4.0, 0.0), neck=(-2.0, 12.0, 0.0), head=(-2.0, 10.0, 0.0)),
                  arms={"r": ((-0.63, 0.32, -0.71), (0.08, -0.50, 0.86)),
                        "l": ((0.62, -0.22, -0.75), (-0.56, -0.80, 0.25))},
                  blade=1.0, fingers={"r": GRIP}, face=FOCUS))
# wind-up: the arm cocks up and back on the right, the torso coils to the right
c.key(0.24, _pose(torso=dict(pelvis=(-0.030, 0.030, -0.085), pelvis_rot=(5.0, -36.0, 0.0),
                              spine=(6.0, -8.0, 0.0), neck=(0.0, 16.0, 0.0), head=(0.0, 14.0, 0.0)),
                  arms={"r": ((-0.60, 0.35, -0.72), (-0.35, 0.40, 0.85)),
                        "l": ((0.60, -0.30, -0.74), (-0.60, -0.72, 0.34))},
                  blade=1.0, fingers={"r": GRIP},
                  face=dict(FOCUS, squint_l=0.35, squint_r=0.35)), ease="out")
# strike: the blade cuts down and across, the hips and chest unwind to the left
c.key(0.40, _pose(torso=dict(pelvis=(0.030, 0.000, -0.095), pelvis_rot=(3.0, -12.0, 0.0),
                              spine=(12.0, 30.0, 0.0), neck=(-4.0, 4.0, 0.0), head=(-3.0, 4.0, 0.0)),
                  arms={"r": ((-0.45, -0.30, -0.84), (0.55, -0.45, -0.70)),
                        "l": ((0.55, -0.30, -0.78), (-0.35, -0.90, 0.15))},
                  blade=1.0, fingers={"r": GRIP}, face=FURY), ease="in")
# follow-through: the blade keeps travelling down-left, the torso is fully unwound
c.key(0.54, _pose(torso=dict(pelvis=(0.040, -0.020, -0.100), pelvis_rot=(2.0, -4.0, 0.0),
                              spine=(14.0, 36.0, 0.0), neck=(-6.0, -2.0, 0.0), head=(-4.0, -2.0, 0.0)),
                  arms={"r": ((-0.38, -0.42, -0.82), (0.66, -0.30, -0.69)),
                        "l": ((0.50, -0.35, -0.79), (-0.30, -0.92, 0.05))},
                  blade=1.0, fingers={"r": GRIP}, face=FURY), ease="out")
# recovery: the arm comes back up, the blade retracts
c.key(0.70, _pose(torso=dict(pelvis=(0.010, 0.020, -0.090), pelvis_rot=(3.0, -16.0, 0.0),
                              spine=(11.0, 24.0, 0.0), neck=(-4.0, 6.0, 0.0), head=(-3.0, 6.0, 0.0)),
                  arms={"r": ((-0.55, -0.10, -0.83), (0.45, -0.80, -0.40)),
                        "l": ((0.58, -0.25, -0.77), (-0.52, -0.83, 0.14))},
                  blade=1.0, fingers={"r": dict(curl=0.7, thumb=0.45, thumb_opp=0.45)},
                  face=dict(FOCUS, squint_l=0.3, squint_r=0.3)))
c.key(0.84, _pose(torso=dict(pelvis=(0.000, 0.010, -0.085), pelvis_rot=(4.0, -24.0, 0.0),
                              spine=(9.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0)),
                  arms={"r": ((-0.60, 0.10, -0.79), (0.44, -0.86, -0.27)),
                        "l": L_GUARD},
                  blade=0.0, fingers={"r": dict(curl=0.55, thumb=0.4, thumb_opp=0.35)}, face=FOCUS))
c.key(0.95, _pose(arms={"r": R_GUARD, "l": L_GUARD}, blade=0.0,
                  fingers={"r": dict(curl=0.55, thumb=0.4, thumb_opp=0.35)}, face=FOCUS))

c.event("BladeExtend", 0.24)
c.event("MeleeHitStart", 0.33)
c.event("MeleeHitEnd", 0.47)
c.event("MeleeRecovery", 0.60)
c.event("BladeRetract", 0.84)

# ---------------------------------------------------------------- melee_2
# Reverse slash: the blade is drawn low across the left hip and cut upward and
# to the right; the weight shifts the other way (front foot first).

c = Clip("melee_2", 0.94, form="one_shot",
         notes="reverse forearm-blade slash, low left to high right, weight rolls front foot to back")

c.key(0.00, _pose(arms={"r": R_GUARD, "l": L_GUARD}, blade=0.0,
                  fingers={"r": dict(curl=0.55, thumb=0.4, thumb_opp=0.35)},
                  face=FOCUS))
# the blade snaps out and the arm drops
c.key(0.10, _pose(torso=dict(pelvis=(0.015, 0.010, -0.095), pelvis_rot=(5.0, -18.0, 0.0),
                              spine=(11.0, 22.0, 0.0), neck=(-5.0, 2.0, 0.0), head=(-4.0, 2.0, 0.0)),
                  arms={"r": ((-0.50, -0.05, -0.86), (0.42, -0.75, -0.51)),
                        "l": ((0.55, -0.30, -0.78), (-0.35, -0.90, 0.15))},
                  blade=1.0, fingers={"r": GRIP}, face=FOCUS))
# preparation: the blade drops low and across the body, the torso coils left
c.key(0.20, _pose(torso=dict(pelvis=(0.035, 0.015, -0.110), pelvis_rot=(6.0, -8.0, 0.0),
                              spine=(14.0, 34.0, 0.0), neck=(-6.0, -4.0, 0.0), head=(-4.0, -4.0, 0.0)),
                  arms={"r": ((-0.35, -0.30, -0.89), (0.30, -0.62, -0.72)),
                        "l": ((0.50, -0.35, -0.79), (-0.30, -0.92, 0.05))},
                  blade=1.0, fingers={"r": GRIP},
                  face=dict(FOCUS, brow_down_l=0.6, brow_down_r=0.6)), ease="out")
# strike: the blade rips upward and out to the right
c.key(0.38, _pose(torso=dict(pelvis=(-0.020, 0.010, -0.090), pelvis_rot=(2.0, -30.0, 0.0),
                              spine=(8.0, 2.0, 0.0), neck=(0.0, 12.0, 0.0), head=(0.0, 10.0, 0.0)),
                  arms={"r": ((-0.52, 0.10, -0.85), (0.10, -0.35, 0.93)),
                        "l": ((0.60, -0.28, -0.75), (-0.55, -0.78, 0.30))},
                  blade=1.0, fingers={"r": GRIP}, face=FURY), ease="in")
# follow-through: the blade finishes high on the right
c.key(0.52, _pose(torso=dict(pelvis=(-0.035, 0.005, -0.085), pelvis_rot=(1.0, -36.0, 0.0),
                              spine=(6.0, -6.0, 0.0), neck=(2.0, 18.0, 0.0), head=(2.0, 16.0, 0.0)),
                  arms={"r": ((-0.60, 0.28, -0.75), (-0.20, 0.10, 0.97)),
                        "l": ((0.62, -0.22, -0.74), (-0.60, -0.72, 0.34))},
                  blade=1.0, fingers={"r": GRIP}, face=FURY), ease="out")
# recovery: the blade retracts, the arm settles back into the guard
c.key(0.70, _pose(torso=dict(pelvis=(-0.010, 0.020, -0.090), pelvis_rot=(3.0, -28.0, 0.0),
                              spine=(8.0, 6.0, 0.0), neck=(0.0, 14.0, 0.0), head=(0.0, 12.0, 0.0)),
                  arms={"r": ((-0.62, 0.25, -0.74), (0.05, -0.60, 0.80)),
                        "l": ((0.61, -0.20, -0.76), (-0.57, -0.77, 0.29))},
                  blade=1.0, fingers={"r": dict(curl=0.7, thumb=0.45, thumb_opp=0.45)},
                  face=FOCUS))
c.key(0.84, _pose(torso=dict(pelvis=(0.000, 0.010, -0.085), pelvis_rot=(4.0, -24.0, 0.0),
                              spine=(9.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0)),
                  arms={"r": ((-0.64, 0.28, -0.72), (0.30, -0.82, -0.30)), "l": L_GUARD},
                  blade=0.0, fingers={"r": dict(curl=0.55, thumb=0.4, thumb_opp=0.35)}, face=FOCUS))
c.key(0.94, _pose(arms={"r": R_GUARD, "l": L_GUARD}, blade=0.0,
                  fingers={"r": dict(curl=0.55, thumb=0.4, thumb_opp=0.35)}, face=FOCUS))

c.event("BladeExtend", 0.20)
c.event("MeleeHitStart", 0.30)
c.event("MeleeHitEnd", 0.44)
c.event("MeleeRecovery", 0.58)
c.event("BladeRetract", 0.84)

# ---------------------------------------------------------------- melee_3
# Committed finisher: a big overhead chop with a forward weight shift and a
# long follow-through that has to be recovered from.

c = Clip("melee_3", 1.08, form="one_shot",
         notes="committed forearm-blade finisher, overhead chop with forward weight shift and long follow-through")

c.key(0.00, _pose(arms={"r": R_GUARD, "l": L_GUARD}, blade=0.0,
                  fingers={"r": dict(curl=0.55, thumb=0.4, thumb_opp=0.35)},
                  face=FOCUS))
# the blade snaps out and the arm starts to climb
c.key(0.05, _pose(torso=dict(pelvis=(-0.005, 0.010, -0.083), pelvis_rot=(5.0, -25.0, 0.0),
                              spine=(6.0, 6.0, 0.0), neck=(1.0, 13.0, 0.0), head=(1.0, 12.0, 0.0)),
                  arms={"r": ((-0.60, 0.29, -0.75), (0.40, -0.82, 0.10)),
                        "l": ((0.61, -0.22, -0.76), (-0.55, -0.80, 0.30))},
                  blade=0.35, fingers={"r": GRIP}, face=FOCUS))
c.key(0.12, _pose(torso=dict(pelvis=(-0.010, 0.025, -0.080), pelvis_rot=(6.0, -27.0, 0.0),
                              spine=(2.0, -4.0, 0.0), neck=(3.0, 16.0, 0.0), head=(3.0, 14.0, 0.0)),
                  arms={"r": ((-0.57, 0.30, -0.77), (0.22, -0.58, 0.78)),
                        "l": ((0.58, -0.27, -0.78), (-0.50, -0.82, 0.28))},
                  blade=0.7, fingers={"r": GRIP}, face=FOCUS))
# big preparation: the blade is raised straight overhead, the body coils back
c.key(0.26, _pose(torso=dict(pelvis=(-0.020, 0.045, -0.075), pelvis_rot=(8.0, -30.0, 0.0),
                              spine=(-4.0, -14.0, 0.0), neck=(6.0, 18.0, 0.0), head=(6.0, 16.0, 0.0)),
                  arms={"r": ((-0.45, 0.30, -0.84), (-0.15, 0.20, 0.96)),
                        "l": ((0.55, -0.25, -0.80), (-0.45, -0.85, 0.26))},
                  blade=1.0, fingers={"r": GRIP},
                  face=dict(FOCUS, brow_down_l=0.6, brow_down_r=0.6)), ease="out")
# the chop: the blade drops through the vertical, the hips drive forward
c.key(0.44, _pose(torso=dict(pelvis=(0.010, -0.060, -0.115), pelvis_rot=(12.0, -14.0, 0.0),
                              spine=(16.0, 16.0, 0.0), neck=(-8.0, 4.0, 0.0), head=(-6.0, 4.0, 0.0)),
                  arms={"r": ((-0.20, -0.55, -0.81), (0.30, -0.35, -0.89)),
                        "l": ((0.40, -0.45, -0.79), (-0.10, -0.98, 0.10))},
                  blade=1.0, fingers={"r": GRIP}, face=FURY), ease="in")
# follow-through: the blade is driven down and across, the body leans over it
c.key(0.60, _pose(torso=dict(pelvis=(0.020, -0.095, -0.130), pelvis_rot=(14.0, -6.0, 0.0),
                              spine=(20.0, 26.0, 0.0), neck=(-10.0, -2.0, 0.0), head=(-8.0, -2.0, 0.0)),
                  arms={"r": ((-0.15, -0.62, -0.77), (0.45, -0.25, -0.86)),
                        "l": ((0.30, -0.50, -0.81), (0.05, -0.99, -0.05))},
                  blade=1.0, fingers={"r": GRIP}, face=FURY), ease="out")
# the long recovery: the blade retracts while the body winds back up
c.key(0.84, _pose(torso=dict(pelvis=(0.005, -0.045, -0.100), pelvis_rot=(9.0, -18.0, 0.0),
                              spine=(13.0, 20.0, 0.0), neck=(-6.0, 6.0, 0.0), head=(-5.0, 6.0, 0.0)),
                  arms={"r": ((-0.40, -0.35, -0.85), (0.35, -0.65, -0.67)),
                        "l": ((0.50, -0.35, -0.79), (-0.30, -0.92, 0.05))},
                  blade=1.0, fingers={"r": dict(curl=0.7, thumb=0.45, thumb_opp=0.45)},
                  face=FOCUS))
c.key(0.96, _pose(torso=dict(pelvis=(0.000, 0.010, -0.085), pelvis_rot=(4.0, -24.0, 0.0),
                              spine=(9.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0)),
                  arms={"r": ((-0.60, 0.10, -0.79), (0.44, -0.86, -0.27)), "l": L_GUARD},
                  blade=0.0, fingers={"r": dict(curl=0.55, thumb=0.4, thumb_opp=0.35)}, face=FOCUS))
c.key(1.08, _pose(arms={"r": R_GUARD, "l": L_GUARD}, blade=0.0,
                  fingers={"r": dict(curl=0.55, thumb=0.4, thumb_opp=0.35)}, face=FOCUS))

c.event("BladeExtend", 0.26)
c.event("MeleeHitStart", 0.32)
c.event("MeleeHitEnd", 0.50)
c.event("MeleeRecovery", 0.68)
c.event("BladeRetract", 0.96)


# ---------------------------------------------------------------- helpers 2

def _reaim_pole(pose, side, u):
    """Keep the elbow on the given direction after the wrist target was moved."""
    sol = PS.solve(pose)
    sh = sol.P["upperarm_" + side]
    u = _n(u)
    arm = pose["arm_" + side]
    d = _n(tuple(float(arm.hand[i]) - float(sh[i]) for i in range(3)))
    k = sum(u[i] * d[i] for i in range(3))
    arm.pole = _n(tuple(u[i] - k * d[i] for i in range(3)))
    return pose


def _palm_at(pose, side, target, elbow=None, iters=8, flex=22.0):
    """Move a wrist target until the palm socket of that hand sits on target.

    The hand field is the wrist; the palm grip socket sits about 7 cm further
    along the fingers, so the wrist target is corrected by the socket error
    until it converges.  elbow optionally re-aims the elbow afterwards.
    """
    arm = pose["arm_" + side]
    hand = [float(c) for c in arm.hand]
    for _ in range(iters):
        arm.hand = tuple(hand)
        arm.wrist = (flex, arm.wrist[1], arm.wrist[2])
        if elbow is not None:
            _reaim_pole(pose, side, elbow)
        sol = PS.solve(pose)
        cur = sol.P["socket_hand_" + side]
        err = [float(target[i]) - float(cur[i]) for i in range(3)]
        hand = [hand[i] + err[i] for i in range(3)]
        if max(abs(e) for e in err) < 5e-5:
            break
    arm.hand = tuple(hand)
    return pose


# ---------------------------------------------------------------- ranged_fire
# Single shot from the right wrist emitter.  The legs stay on the base stance
# so the clip can be layered over a moving lower body.

R_AIM = ((-0.05, -0.45, -0.89), (0.00, -1.00, 0.02), 10.0)
R_FIRE = ((-0.05, -0.45, -0.89), (0.00, -1.00, 0.02), 26.0)
R_KICK = ((-0.02, -0.40, -0.92), (0.06, -0.92, 0.39), 18.0)
R_KICK2 = ((-0.08, -0.34, -0.94), (0.12, -0.86, 0.49), 16.0)

c = Clip("ranged_fire", 0.40, form="one_shot", layer="upper_body",
         notes="wrist-emitter single shot: raise, fire, recoil, recover; legs stay on the base stance")

c.key(0.00, _pose(torso=dict(spine=(8.0, 12.0, 0.0), neck=(-2.0, 8.0, 0.0), head=(-2.0, 5.0, 0.0)),
                  arms={"r": ((-0.40, 0.18, -0.90), (0.22, -0.92, -0.33), 12.0)},
                  face=FOCUS))
# the emitter comes up and levels out on the target
c.key(0.06, _pose(torso=dict(spine=(5.0, 8.0, 0.0), neck=(-1.0, 4.0, 0.0), head=(-1.0, 2.0, 0.0)),
                  arms={"r": R_AIM, "l": ((0.58, -0.28, -0.77), (-0.50, -0.85, 0.24), 16.0)},
                  face=dict(FOCUS, eye_l_yaw=0.1, eye_r_yaw=0.1)), ease="out")
# the shot: the wrist snaps, the emitter is on target
c.key(0.11, _pose(torso=dict(spine=(4.0, 7.0, 0.0), neck=(-1.0, 4.0, 0.0), head=(-1.0, 2.0, 0.0)),
                  arms={"r": R_FIRE, "l": ((0.58, -0.28, -0.77), (-0.50, -0.85, 0.24), 16.0)},
                  face=dict(FOCUS, squint_l=0.35, squint_r=0.35)), ease="in")
# recoil: the forearm kicks up and the shoulder pulls back
c.key(0.17, _pose(torso=dict(spine=(7.0, 11.0, 0.0), neck=(-3.0, 8.0, 0.0), head=(-3.0, 5.0, 0.0)),
                  arms={"r": R_KICK, "l": ((0.60, -0.24, -0.76), (-0.53, -0.83, 0.26), 16.0)},
                  face=dict(FOCUS, squint_l=0.4, squint_r=0.4)), ease="out")
# the arm settles back onto the target
c.key(0.27, _pose(torso=dict(spine=(5.0, 8.0, 0.0), neck=(-1.0, 4.0, 0.0), head=(-1.0, 2.0, 0.0)),
                  arms={"r": ((-0.05, -0.45, -0.89), (0.00, -1.00, 0.02), 14.0),
                        "l": ((0.58, -0.28, -0.77), (-0.50, -0.85, 0.24), 16.0)},
                  face=FOCUS))
# back to the guard
c.key(0.40, _pose(torso=dict(spine=(8.0, 12.0, 0.0), neck=(-2.0, 8.0, 0.0), head=(-2.0, 5.0, 0.0)),
                  arms={"r": ((-0.40, 0.18, -0.90), (0.22, -0.92, -0.33), 12.0)},
                  face=FOCUS))

c.event("Muzzle", 0.11)

# ---------------------------------------------------------------- ranged_burst
# Three shots in a row, each with its own muzzle flash and recoil.

c = Clip("ranged_burst", 0.72, form="one_shot", layer="upper_body",
         notes="three-shot wrist-emitter burst, one recoil per shot; legs stay on the base stance")

c.key(0.00, _pose(torso=dict(spine=(8.0, 12.0, 0.0), neck=(-2.0, 8.0, 0.0), head=(-2.0, 5.0, 0.0)),
                  arms={"r": ((-0.40, 0.18, -0.90), (0.22, -0.92, -0.33), 12.0)},
                  face=FOCUS))
c.key(0.06, _pose(torso=dict(spine=(5.0, 8.0, 0.0), neck=(-1.0, 4.0, 0.0), head=(-1.0, 2.0, 0.0)),
                  arms={"r": R_AIM, "l": ((0.58, -0.28, -0.77), (-0.50, -0.85, 0.24), 16.0)},
                  face=dict(FOCUS, eye_l_yaw=0.1, eye_r_yaw=0.1)), ease="out")
# shot 1
c.key(0.12, _pose(torso=dict(spine=(4.0, 7.0, 0.0), neck=(-1.0, 4.0, 0.0), head=(-1.0, 2.0, 0.0)),
                  arms={"r": R_FIRE, "l": ((0.58, -0.28, -0.77), (-0.50, -0.85, 0.24), 16.0)},
                  face=dict(FOCUS, squint_l=0.35, squint_r=0.35)), ease="in")
c.key(0.17, _pose(torso=dict(spine=(7.0, 11.0, 0.0), neck=(-3.0, 8.0, 0.0), head=(-3.0, 5.0, 0.0)),
                  arms={"r": R_KICK, "l": ((0.60, -0.24, -0.76), (-0.53, -0.83, 0.26), 16.0)},
                  face=dict(FOCUS, squint_l=0.4, squint_r=0.4)), ease="out")
# shot 2
c.key(0.29, _pose(torso=dict(spine=(4.5, 7.5, 0.0), neck=(-1.5, 5.0, 0.0), head=(-1.5, 2.0, 0.0)),
                  arms={"r": R_FIRE, "l": ((0.57, -0.29, -0.77), (-0.49, -0.85, 0.24), 16.0)},
                  face=dict(FOCUS, squint_l=0.4, squint_r=0.4)), ease="in")
c.key(0.34, _pose(torso=dict(spine=(7.0, 11.0, 0.0), neck=(-3.0, 8.0, 0.0), head=(-3.0, 5.0, 0.0)),
                  arms={"r": R_KICK2, "l": ((0.60, -0.24, -0.76), (-0.53, -0.83, 0.26), 16.0)},
                  face=dict(FOCUS, squint_l=0.45, squint_r=0.45)), ease="out")
# shot 3, the last one rocks the whole upper body
c.key(0.46, _pose(torso=dict(spine=(5.0, 9.0, 0.0), neck=(-2.0, 6.0, 0.0), head=(-2.0, 3.0, 0.0)),
                  arms={"r": R_FIRE, "l": ((0.55, -0.31, -0.78), (-0.47, -0.86, 0.23), 16.0)},
                  face=dict(FOCUS, squint_l=0.45, squint_r=0.45)), ease="in")
c.key(0.52, _pose(torso=dict(spine=(8.0, 14.0, 0.0), neck=(-4.0, 10.0, 0.0), head=(-4.0, 6.0, 0.0)),
                  arms={"r": ((-0.08, -0.34, -0.94), (0.12, -0.86, 0.49), 14.0),
                        "l": ((0.61, -0.22, -0.75), (-0.54, -0.82, 0.27), 16.0)},
                  face=dict(FOCUS, squint_l=0.5, squint_r=0.5, jaw_open=0.2)), ease="out")
# recover to the guard
c.key(0.64, _pose(torso=dict(spine=(6.0, 10.0, 0.0), neck=(-2.0, 6.0, 0.0), head=(-2.0, 3.0, 0.0)),
                  arms={"r": ((-0.25, -0.05, -0.96), (0.15, -0.96, -0.22), 12.0),
                        "l": ((0.59, -0.26, -0.76), (-0.51, -0.84, 0.25), 16.0)},
                  face=FOCUS))
c.key(0.72, _pose(torso=dict(spine=(8.0, 12.0, 0.0), neck=(-2.0, 8.0, 0.0), head=(-2.0, 5.0, 0.0)),
                  arms={"r": ((-0.40, 0.18, -0.90), (0.22, -0.92, -0.33), 12.0)},
                  face=FOCUS))

c.event("Muzzle", 0.12)
c.event("Muzzle", 0.29)
c.event("Muzzle", 0.46)


# ---------------------------------------------------------------- reload
# The power cell is docked in the right forearm.  The left palm grips it
# (socket_hand_l on socket_cell), pulls it clear of the housing, holds it up
# and seats it back.  The cell field is a discrete switch, so a key is placed
# one frame either side of the hand-over time.

R_PRESENT = ((0.25, -0.75, -0.61), (0.15, -0.93, 0.33))
R_LOOSE = ((0.05, -0.80, -0.59), (0.30, -0.88, 0.36))
R_SEATED = ((0.20, -0.77, -0.59), (0.18, -0.92, 0.34))

L_ELBOW = (0.60, -0.30, -0.74)
L_ELBOW_OUT = (0.82, -0.12, -0.56)

T_RELOAD = dict(spine=(14.0, 8.0, 0.0), neck=(14.0, 6.0, 0.0), head=(10.0, 4.0, 0.0))
T_LOOK = dict(spine=(13.0, 12.0, 0.0), neck=(12.0, 10.0, 0.0), head=(9.0, 7.0, 0.0))
T_READY = dict(spine=(10.0, 10.0, 0.0), neck=(6.0, 8.0, 0.0), head=(4.0, 5.0, 0.0))

CELL_DOCK = PS.solve(_pose(torso=T_RELOAD, arms={"r": R_PRESENT})).P["socket_cell"]


def _reload_pose(right, palm=None, elbow=None, cell="forearm", torso=None, grip=True):
    """Right forearm presented, left palm placed on a target point."""
    p = _pose(torso=torso if torso is not None else T_RELOAD, arms={"r": right})
    p.set(cell=cell)
    if palm is not None:
        _palm_at(p, "l", palm, elbow=elbow, flex=24.0)
        if grip:
            p["fingers_l"].update(curl=0.9, thumb=0.65, thumb_opp=0.75)
    return p


c = Clip("reload", 1.80, form="one_shot",
         notes="right-forearm power cell swap: the left palm grips the cell, pulls it out, seats it back")

# ready stance
c.key(0.00, _pose(torso=T_READY,
                  arms={"r": ((-0.45, 0.05, -0.89), (0.30, -0.90, -0.31), 12.0)}, face=FOCUS))
# the right forearm swings across the body and presents the cell
c.key(0.20, _reload_pose(R_PRESENT, cell="forearm"))
# the left hand reaches the cell
c.key(0.38, _reload_pose(R_PRESENT, palm=CELL_DOCK, elbow=L_ELBOW, cell="forearm"))
# the hand-over: the cell leaves the forearm housing at t = 0.45
c.key(0.45 - 1.0 / 60.0, _reload_pose(R_PRESENT, palm=CELL_DOCK, elbow=L_ELBOW, cell="forearm"))
c.key(0.45 + 1.0 / 60.0, _reload_pose(R_PRESENT, palm=CELL_DOCK, elbow=L_ELBOW, cell="hand_l"))
# the cell is pulled clear and dropped into the left hand
c.key(0.64, _reload_pose(R_LOOSE, palm=(-0.05, -0.20, 1.00), elbow=L_ELBOW, cell="hand_l"))
# the cell is held up and checked
c.key(0.92, _reload_pose(R_LOOSE, palm=(0.16, -0.22, 1.10), elbow=L_ELBOW_OUT, cell="hand_l",
                         torso=T_LOOK))
# the cell travels back to the housing
c.key(1.12, _reload_pose(R_LOOSE, palm=(-0.02, -0.30, 1.13), elbow=L_ELBOW, cell="hand_l"))
# the palm is back on the cell
c.key(1.26, _reload_pose(R_PRESENT, palm=CELL_DOCK, elbow=L_ELBOW, cell="hand_l"))
# the hand-over back: the cell is seated at t = 1.30
c.key(1.30 - 1.0 / 60.0, _reload_pose(R_PRESENT, palm=CELL_DOCK, elbow=L_ELBOW, cell="hand_l"))
c.key(1.30 + 1.0 / 60.0, _reload_pose(R_PRESENT, palm=CELL_DOCK, elbow=L_ELBOW, cell="forearm"))
# the left hand lets go and returns to the guard
c.key(1.48, _reload_pose(R_SEATED, palm=(0.04, -0.28, 1.15), elbow=L_ELBOW, cell="forearm"))
c.key(1.64, _pose(torso=T_RELOAD, arms={"r": R_SEATED}, face=FOCUS))
c.key(1.80, _pose(torso=T_READY,
                  arms={"r": ((-0.45, 0.05, -0.89), (0.30, -0.90, -0.31), 12.0)}, face=FOCUS))

c.event("ReloadCellOut", 0.45)
c.event("ReloadCellIn", 1.30)


# ---------------------------------------------------------------- cast_directional
# A directional release: the charge is pulled back to the right hip, then the
# open palm drives the cast towards a point in front and to the character's
# left.  The head follows the release direction.

CAST_TARGET = (2.20, -2.60, 1.25)
CAST_DIR = (0.680, -0.731, -0.031)
CAST_FINGERS = (0.020, -0.022, 0.999)

c = Clip("cast_directional", 0.90, form="one_shot",
         notes="directional cast: charge at the right hip, release with an open palm towards the target")

c.key(0.00, _pose(torso=dict(spine=(9.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0)),
                  arms={"r": R_GUARD, "l": L_GUARD}, face=FOCUS))
# the charge is drawn back to the right hip and the torso coils
c.key(0.22, _pose(torso=dict(pelvis_rot=(4.0, -30.0, 0.0), spine=(7.0, 2.0, 0.0),
                              neck=(0.0, 14.0, 0.0), head=(0.0, 12.0, 0.0),
                              look=CAST_TARGET, look_w=0.35),
                  arms={"r": ((-0.35, -0.55, -0.76), (0.15, -0.55, -0.82)),
                        "l": ((0.58, -0.30, -0.76), (-0.52, -0.83, 0.24))},
                  fingers={"r": dict(curl=0.75, thumb=0.55, thumb_opp=0.5)}, face=FOCUS))
# the charge peaks in the hand
c.key(0.42, _pose(torso=dict(pelvis_rot=(4.0, -34.0, 0.0), spine=(5.0, -4.0, 0.0),
                              neck=(2.0, 18.0, 0.0), head=(2.0, 16.0, 0.0),
                              look=CAST_TARGET, look_w=0.7),
                  arms={"r": ((-0.40, -0.50, -0.77), (0.20, -0.50, -0.84)),
                        "l": ((0.55, -0.34, -0.77), (-0.48, -0.85, 0.22))},
                  fingers={"r": dict(curl=0.95, thumb=0.7, thumb_opp=0.65)}, face=FOCUS))
# the release: the palm drives forward and left towards the target
c.key(0.58, _pose(torso=dict(pelvis_rot=(3.0, -12.0, 0.0), spine=(11.0, 28.0, 0.0),
                              neck=(-2.0, 10.0, 0.0), head=(-2.0, 8.0, 0.0),
                              look=CAST_TARGET, look_w=1.0),
                  arms={"r": ((0.05, -0.72, -0.69), CAST_DIR),
                        "l": ((0.52, -0.36, -0.78), (-0.45, -0.86, 0.26))},
                  hand_dir={"r": (CAST_FINGERS, CAST_DIR)},
                  fingers={"r": dict(curl=0.05, thumb=0.15, thumb_opp=0.1)},
                  face=dict(FOCUS, squint_l=0.45, squint_r=0.45, jaw_open=0.25)), ease="in")
# follow through
c.key(0.72, _pose(torso=dict(pelvis_rot=(3.0, -6.0, 0.0), spine=(12.0, 32.0, 0.0),
                              neck=(-3.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
                              look=CAST_TARGET, look_w=1.0),
                  arms={"r": ((0.10, -0.70, -0.70), (0.66, -0.74, -0.04)),
                        "l": ((0.50, -0.38, -0.79), (-0.42, -0.88, 0.24))},
                  hand_dir={"r": (CAST_FINGERS, CAST_DIR)},
                  fingers={"r": dict(curl=0.05, thumb=0.15, thumb_opp=0.1)},
                  face=dict(FOCUS, squint_l=0.4, squint_r=0.4)), ease="out")
# back to the guard
c.key(0.90, _pose(torso=dict(spine=(9.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
                              look=CAST_TARGET, look_w=0.0),
                  arms={"r": R_GUARD, "l": L_GUARD}, face=FOCUS))

c.event("CastRelease", 0.58)

# ---------------------------------------------------------------- cast_ground
# A ground targeted cast: the character folds over, points the open palm at the
# ground in front of it, releases and then takes the impact of the cast.

GROUND_POINT = (0.05, -0.85, 0.00)
GROUND_DIR = (0.041, -0.500, -0.866)
GROUND_PALM = _perp((0.0, 0.0, -1.0), GROUND_DIR)
GROUND_FINGERS = GROUND_DIR

c = Clip("cast_ground", 1.20, form="one_shot",
         notes="ground cast: fold over, point the palm at the ground, release, then take the impact")

c.key(0.00, _pose(torso=dict(spine=(9.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
                              look=GROUND_POINT, look_w=0.0),
                  arms={"r": R_GUARD, "l": L_GUARD}, face=FOCUS))
# the body folds over and the casting hand reaches down
c.key(0.30, _pose(torso=dict(pelvis=(0.0, 0.02, -0.120), pelvis_rot=(10.0, -22.0, 0.0),
                              spine=(18.0, 12.0, 0.0), neck=(14.0, 10.0, 0.0), head=(12.0, 8.0, 0.0),
                              look=GROUND_POINT, look_w=0.6),
                  arms={"r": ((-0.15, -0.45, -0.88), (0.12, -0.62, -0.78)),
                        "l": ((0.55, -0.32, -0.77), (-0.50, -0.84, 0.25))},
                  fingers={"r": dict(curl=0.6, thumb=0.5, thumb_opp=0.5)}, face=FOCUS))
# the hand reaches the ground target, palm down
c.key(0.55, _pose(torso=dict(pelvis=(0.0, 0.03, -0.140), pelvis_rot=(13.0, -20.0, 0.0),
                              spine=(24.0, 10.0, 0.0), neck=(20.0, 8.0, 0.0), head=(16.0, 6.0, 0.0),
                              look=GROUND_POINT, look_w=1.0),
                  arms={"r": ((-0.05, -0.35, -0.93), GROUND_DIR),
                        "l": ((0.52, -0.36, -0.78), (-0.46, -0.86, 0.24))},
                  hand_dir={"r": (GROUND_FINGERS, GROUND_PALM)},
                  fingers={"r": dict(curl=0.15, thumb=0.2, thumb_opp=0.15)}, face=FOCUS))
# the cast leaves the hand and lands on the ground
c.key(0.70, _pose(torso=dict(pelvis=(0.0, 0.03, -0.155), pelvis_rot=(15.0, -20.0, 0.0),
                              spine=(26.0, 10.0, 0.0), neck=(22.0, 8.0, 0.0), head=(18.0, 6.0, 0.0),
                              look=GROUND_POINT, look_w=1.0),
                  arms={"r": ((-0.02, -0.33, -0.94), GROUND_DIR),
                        "l": ((0.50, -0.38, -0.79), (-0.44, -0.87, 0.23))},
                  hand_dir={"r": (GROUND_FINGERS, GROUND_PALM)},
                  fingers={"r": dict(curl=0.1, thumb=0.15, thumb_opp=0.1)},
                  face=dict(FOCUS, squint_l=0.4, squint_r=0.4)), ease="out")
# the hand withdraws and the body comes back up
c.key(0.95, _pose(torso=dict(pelvis=(0.0, 0.02, -0.110), pelvis_rot=(8.0, -23.0, 0.0),
                              spine=(16.0, 12.0, 0.0), neck=(12.0, 10.0, 0.0), head=(9.0, 8.0, 0.0),
                              look=GROUND_POINT, look_w=0.5),
                  arms={"r": ((-0.20, -0.42, -0.88), (0.16, -0.66, -0.74)),
                        "l": ((0.56, -0.31, -0.76), (-0.51, -0.83, 0.26))},
                  fingers={"r": dict(curl=0.5, thumb=0.45, thumb_opp=0.4)}, face=FOCUS))
c.key(1.20, _pose(torso=dict(spine=(9.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0),
                              look=GROUND_POINT, look_w=0.0),
                  arms={"r": R_GUARD, "l": L_GUARD}, face=FOCUS))

c.event("CastRelease", 0.55)
c.event("CastImpact", 0.70)

# ---------------------------------------------------------------- cast_self
# A self centred cast: both hands gather at the chest core and burst outwards.

c = Clip("cast_self", 0.85, form="one_shot",
         notes="self cast: both hands gather at the chest core and burst outwards")

CORE_L = (-0.075, -0.150, 1.235)
CORE_R = (0.075, -0.150, 1.235)

c.key(0.00, _pose(torso=dict(spine=(9.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0)),
                  arms={"r": R_GUARD, "l": L_GUARD}, face=FOCUS))
# the hands come up to the core
c.key(0.24, _pose(torso=dict(pelvis=(0.0, 0.01, -0.095), pelvis_rot=(6.0, -20.0, 0.0),
                              spine=(12.0, 10.0, 0.0), neck=(-2.0, 10.0, 0.0), head=(-2.0, 8.0, 0.0)),
                  arms={"r": ((0.02, -0.72, -0.69), (-0.35, -0.60, -0.72)),
                        "l": ((-0.02, -0.72, -0.69), (0.35, -0.60, -0.72))},
                  hand_dir={"r": ((0.0, 0.0, -1.0), (-0.62, -0.35, -0.70)),
                            "l": ((0.0, 0.0, -1.0), (0.62, -0.35, -0.70))},
                  fingers={"r": dict(curl=0.8, thumb=0.6, thumb_opp=0.6),
                           "l": dict(curl=0.8, thumb=0.6, thumb_opp=0.6)}, face=FOCUS))
# the charge concentrates between the palms
c.key(0.40, _pose(torso=dict(pelvis=(0.0, 0.01, -0.100), pelvis_rot=(7.0, -18.0, 0.0),
                              spine=(14.0, 8.0, 0.0), neck=(0.0, 12.0, 0.0), head=(0.0, 10.0, 0.0)),
                  arms={"r": ((0.04, -0.74, -0.67), (-0.42, -0.56, -0.71)),
                        "l": ((-0.04, -0.74, -0.67), (0.42, -0.56, -0.71))},
                  hand_dir={"r": ((0.0, 0.0, -1.0), (-0.62, -0.35, -0.70)),
                            "l": ((0.0, 0.0, -1.0), (0.62, -0.35, -0.70))},
                  fingers={"r": dict(curl=0.95, thumb=0.7, thumb_opp=0.7),
                           "l": dict(curl=0.95, thumb=0.7, thumb_opp=0.7)},
                  face=dict(FOCUS, brow_down_l=0.7, brow_down_r=0.7, squint_l=0.35, squint_r=0.35)))
# the burst: the palms drive forward and open
c.key(0.54, _pose(torso=dict(pelvis=(0.0, 0.02, -0.090), pelvis_rot=(2.0, -22.0, 0.0),
                              spine=(6.0, 16.0, 0.0), neck=(-8.0, 6.0, 0.0), head=(-7.0, 4.0, 0.0)),
                  arms={"r": ((0.18, -0.66, -0.73), (-0.18, -0.95, -0.26)),
                        "l": ((-0.18, -0.66, -0.73), (0.18, -0.95, -0.26))},
                  hand_dir={"r": ((-0.2, 0.0, 0.98), (-0.10, -0.97, 0.22)),
                            "l": ((0.2, 0.0, 0.98), (0.10, -0.97, 0.22))},
                  fingers={"r": dict(curl=0.05, thumb=0.2, thumb_opp=0.1),
                           "l": dict(curl=0.05, thumb=0.2, thumb_opp=0.1)},
                  face=dict(FOCUS, squint_l=0.5, squint_r=0.5, jaw_open=0.4)), ease="in")
# the burst holds, then the hands come back down
c.key(0.68, _pose(torso=dict(pelvis=(0.0, 0.01, -0.095), pelvis_rot=(4.0, -22.0, 0.0),
                              spine=(8.0, 15.0, 0.0), neck=(-5.0, 8.0, 0.0), head=(-4.0, 6.0, 0.0)),
                  arms={"r": ((0.14, -0.68, -0.72), (-0.24, -0.93, -0.28)),
                        "l": ((-0.14, -0.68, -0.72), (0.24, -0.93, -0.28))},
                  hand_dir={"r": ((-0.2, 0.0, 0.98), (-0.10, -0.97, 0.22)),
                            "l": ((0.2, 0.0, 0.98), (0.10, -0.97, 0.22))},
                  fingers={"r": dict(curl=0.1, thumb=0.2, thumb_opp=0.15),
                           "l": dict(curl=0.1, thumb=0.2, thumb_opp=0.15)},
                  face=dict(FOCUS, squint_l=0.45, squint_r=0.45)), ease="out")
c.key(0.85, _pose(torso=dict(spine=(9.0, 14.0, 0.0), neck=(-4.0, 8.0, 0.0), head=(-3.0, 6.0, 0.0)),
                  arms={"r": R_GUARD, "l": L_GUARD}, face=FOCUS))

c.event("CastRelease", 0.54)


# ---------------------------------------------------------------- hit reactions
# Additive reactions: they start and end exactly on idle_combat frame 0 and
# only deviate in the reacting bones, so they can be layered over locomotion
# without the planted feet snapping.

BASE_POSE = CLIPS["idle_combat"].at(0.0)

PAIN = dict(squint_l=0.9, squint_r=0.9, brow_down_l=0.7, brow_down_r=0.7,
            brow_inner_up_l=0.5, brow_inner_up_r=0.5, lip_corner_l=-0.5, lip_corner_r=-0.5,
            lips_press=0.5, jaw_open=0.25)
STUNNED = dict(squint_l=0.85, squint_r=0.85, brow_down_l=0.6, brow_down_r=0.6,
               lip_corner_l=-0.45, lip_corner_r=-0.45, lips_press=0.45, jaw_open=0.35)


def _hit_pose(base, d_spine=(0.0, 0.0, 0.0), d_neck=(0.0, 0.0, 0.0), d_head=(0.0, 0.0, 0.0),
              d_pelvis=(0.0, 0.0, 0.0), d_pelvis_rot=(0.0, 0.0, 0.0),
              d_clav_l=(0.0, 0.0), d_clav_r=(0.0, 0.0),
              hand_l=None, hand_r=None, face=None):
    """The idle stance plus a reaction delta."""
    p = base.copy()
    p.spine = tuple(float(base.spine[i]) + d_spine[i] for i in range(3))
    p.neck = tuple(float(base.neck[i]) + d_neck[i] for i in range(3))
    p.head = tuple(float(base.head[i]) + d_head[i] for i in range(3))
    p.pelvis = tuple(float(base.pelvis[i]) + d_pelvis[i] for i in range(3))
    p.pelvis_rot = tuple(float(base.pelvis_rot[i]) + d_pelvis_rot[i] for i in range(3))
    p.clav_l = tuple(float(base.clav_l[i]) + d_clav_l[i] for i in range(2))
    p.clav_r = tuple(float(base.clav_r[i]) + d_clav_r[i] for i in range(2))
    for side, off in (("l", hand_l), ("r", hand_r)):
        if off is None:
            continue
        arm = p["arm_" + side]
        arm.hand = tuple(float(arm.hand[i]) + off[i] for i in range(3))
    if face:
        p.face.update(face)
    return p


# hit from the front: the torso is driven back, the head whips back, the arms
# come up in a protective flinch
c = Clip("hit_f", 0.30, form="additive", layer="additive", additive_base="idle_combat",
         notes="additive reaction to a hit from the front: torso driven back, arms flinch up")
c.key(0.00, BASE_POSE.copy())
c.key(0.04, _hit_pose(BASE_POSE, d_spine=(4.0, 0.0, 0.0), d_neck=(3.0, 0.0, 0.0), d_head=(4.0, 0.0, 0.0),
                      d_pelvis=(0.0, 0.0, -0.008),
                      hand_l=(-0.010, -0.020, 0.020), hand_r=(0.010, -0.020, 0.020)))
c.key(0.09, _hit_pose(BASE_POSE, d_spine=(-13.0, -2.0, 0.0), d_neck=(-10.0, -2.0, 0.0),
                      d_head=(-14.0, -2.0, 0.0), d_pelvis=(0.0, -0.012, -0.022),
                      d_pelvis_rot=(-3.0, 0.0, 0.0), d_clav_l=(-4.0, 0.0), d_clav_r=(-4.0, 0.0),
                      hand_l=(-0.030, -0.050, 0.060), hand_r=(0.030, -0.050, 0.060), face=PAIN))
c.key(0.17, _hit_pose(BASE_POSE, d_spine=(-6.0, -1.0, 0.0), d_neck=(-5.0, -1.0, 0.0),
                      d_head=(-7.0, -1.0, 0.0), d_pelvis=(0.0, -0.006, -0.012),
                      hand_l=(-0.015, -0.025, 0.030), hand_r=(0.015, -0.025, 0.030),
                      face=dict(PAIN, squint_l=0.7, squint_r=0.7, jaw_open=0.15)))
c.key(0.30, BASE_POSE.copy())

# hit from the back: the torso folds forward, the head snaps forward, the arms
# fly out in front
c = Clip("hit_b", 0.30, form="additive", layer="additive", additive_base="idle_combat",
         notes="additive reaction to a hit from the back: torso folds forward, arms fly out")
c.key(0.00, BASE_POSE.copy())
c.key(0.04, _hit_pose(BASE_POSE, d_spine=(3.0, 0.0, 0.0), d_neck=(3.0, 0.0, 0.0), d_head=(4.0, 0.0, 0.0),
                      d_pelvis=(0.0, 0.0, -0.008),
                      hand_l=(-0.010, -0.015, 0.015), hand_r=(0.010, -0.015, 0.015)))
c.key(0.09, _hit_pose(BASE_POSE, d_spine=(15.0, 2.0, 0.0), d_neck=(12.0, 2.0, 0.0),
                      d_head=(16.0, 2.0, 0.0), d_pelvis=(0.0, -0.015, -0.020),
                      d_pelvis_rot=(4.0, 0.0, 0.0), d_clav_l=(5.0, 0.0), d_clav_r=(5.0, 0.0),
                      hand_l=(-0.010, -0.070, 0.050), hand_r=(0.010, -0.070, 0.050), face=PAIN))
c.key(0.17, _hit_pose(BASE_POSE, d_spine=(7.0, 1.0, 0.0), d_neck=(6.0, 1.0, 0.0),
                      d_head=(8.0, 1.0, 0.0), d_pelvis=(0.0, -0.008, -0.010),
                      hand_l=(-0.005, -0.035, 0.025), hand_r=(0.005, -0.035, 0.025),
                      face=dict(PAIN, squint_l=0.7, squint_r=0.7, jaw_open=0.15)))
c.key(0.30, BASE_POSE.copy())

# hit from the character's left: the body is shoved to the right, the chest
# twists away from the impact
c = Clip("hit_l", 0.30, form="additive", layer="additive", additive_base="idle_combat",
         notes="additive reaction to a hit from the character's left: body shoved right, chest twists away")
c.key(0.00, BASE_POSE.copy())
c.key(0.04, _hit_pose(BASE_POSE, d_spine=(0.0, 0.0, -3.0), d_neck=(0.0, 0.0, -3.0), d_head=(0.0, 0.0, -4.0),
                      d_pelvis=(0.0, 0.0, -0.008),
                      hand_l=(-0.010, -0.010, 0.010), hand_r=(0.010, 0.000, 0.010)))
c.key(0.09, _hit_pose(BASE_POSE, d_spine=(0.0, 7.0, -12.0), d_neck=(0.0, 6.0, -10.0),
                      d_head=(0.0, 6.0, -14.0), d_pelvis=(-0.012, 0.0, -0.020),
                      d_pelvis_rot=(0.0, 2.0, -5.0), d_clav_l=(-3.0, 0.0), d_clav_r=(4.0, 0.0),
                      hand_l=(-0.030, -0.040, 0.030), hand_r=(0.030, -0.010, 0.020), face=STUNNED))
c.key(0.17, _hit_pose(BASE_POSE, d_spine=(0.0, 3.0, -6.0), d_neck=(0.0, 3.0, -5.0),
                      d_head=(0.0, 3.0, -7.0), d_pelvis=(-0.006, 0.0, -0.010),
                      hand_l=(-0.015, -0.020, 0.015), hand_r=(0.015, -0.005, 0.010),
                      face=dict(STUNNED, squint_l=0.65, squint_r=0.65, jaw_open=0.2)))
c.key(0.30, BASE_POSE.copy())

# hit from the character's right: the mirror of hit_l
c = Clip("hit_r", 0.30, form="additive", layer="additive", additive_base="idle_combat",
         notes="additive reaction to a hit from the character's right: body shoved left, chest twists away")
c.key(0.00, BASE_POSE.copy())
c.key(0.04, _hit_pose(BASE_POSE, d_spine=(0.0, 0.0, 3.0), d_neck=(0.0, 0.0, 3.0), d_head=(0.0, 0.0, 4.0),
                      d_pelvis=(0.0, 0.0, -0.008),
                      hand_l=(-0.010, 0.000, 0.010), hand_r=(0.010, -0.010, 0.010)))
c.key(0.09, _hit_pose(BASE_POSE, d_spine=(0.0, -7.0, 12.0), d_neck=(0.0, -6.0, 10.0),
                      d_head=(0.0, -6.0, 14.0), d_pelvis=(0.012, 0.0, -0.020),
                      d_pelvis_rot=(0.0, -2.0, 5.0), d_clav_l=(4.0, 0.0), d_clav_r=(-3.0, 0.0),
                      hand_l=(-0.030, -0.010, 0.020), hand_r=(0.030, -0.040, 0.030), face=STUNNED))
c.key(0.17, _hit_pose(BASE_POSE, d_spine=(0.0, -3.0, 6.0), d_neck=(0.0, -3.0, 5.0),
                      d_head=(0.0, -3.0, 7.0), d_pelvis=(0.006, 0.0, -0.010),
                      hand_l=(-0.015, -0.005, 0.010), hand_r=(0.015, -0.020, 0.015),
                      face=dict(STUNNED, squint_l=0.65, squint_r=0.65, jaw_open=0.2)))
c.key(0.30, BASE_POSE.copy())
