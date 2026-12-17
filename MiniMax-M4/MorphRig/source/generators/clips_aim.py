"""Aim grid poses and emotes for the MorphRig Operative.

Nine calibrated aim poses (pitch down / level / up, each with yaw left /
center / right) and three emotes (greet, victory, defeat).

The aim poses are a reusable upper-body layer: the pelvis, legs and feet come
from one common base (idle_combat frame 0) for all nine samples, so the grid
can be blended without the planted legs rotating through the floor.  Only the
spine, neck, head, clavicles, arms and face differ between the samples, and
the wrists and shoulders stay put, so neighbouring samples cross-fade cleanly.

Aiming
------
The wrist emitter socket is *not* parallel to the forearm bone: the muzzle
axis sits 4.5 deg off the bone axis (see _A below).  So the forearm cannot
simply be laid along the target - with the forearm frame (f = forearm
direction, n = forearm dorsal direction, c = f x n) the muzzle direction is

    muzzle = a0 * c + a1 * f + a2 * n

with (a0, a1, a2) the muzzle axis expressed in the forearm's rest frame.
_aim_forearm() solves that exactly: it picks the dorsal direction n
perpendicular to the target, tilts the forearm by a0 so that the *muzzle*
lands on the target, and places the elbow below and slightly outside the line
of fire.  The emitter therefore points at the target exactly (the solver
gives 0.00 deg; the checker allows 3 deg).

Conventions (see CLIP_AUTHORING.md): metres, Z up, the character faces -Y,
character LEFT is +X.  Authoring rotations are (pitch, yaw, roll) degrees;
pitch > 0 tips forward/down, yaw > 0 turns toward the character's left.
"""
import math

import numpy as np

import clips_combat as CB          # noqa: F401 -- pulls in clips_locomotion, which registers idle_combat
import pose as PS
import rig_def as R
import skeleton_def as S
from clipdef import CLIPS, Clip
from clips_common import blink
from mathutil import Rx, Rz, V, unit

# The real bone lengths: clips_combat.L1 / L2 are rounded constants and the
# solver uses the true lengths, which puts the forearm about 0.3 deg off the
# wanted line if the rounded values are used.
_BONE_LEN = {s: (float(np.linalg.norm(PS.REST_HEAD["lowerarm_" + s] - PS.REST_HEAD["upperarm_" + s])),
                 float(np.linalg.norm(PS.REST_HEAD["hand_" + s] - PS.REST_HEAD["lowerarm_" + s])))
              for s in ("l", "r")}

# idle_combat frame 0: every aim pose and every emote starts and ends here.
IDLE = CLIPS["idle_combat"].at(0.0)

# ---------------------------------------------------------------- muzzle
# The muzzle socket axis in the right forearm's rest frame.  a1 is the bone
# axis component, a0 the offset of the socket and a2 the roll component
# (a2 is ~0 here, so the muzzle lies in the plane of the bend).
_MZ = S.BONE_BY_NAME["socket_emitter_muzzle"]
_MZ_AXIS = V(*_MZ["tail"]) - V(*_MZ["head"])
_A = unit(PS.REST_ROT["lowerarm_r"].T @ _MZ_AXIS)      # (a0, a1, a2)

# the character's own right, used as the forearm's dorsal direction
_RIGHT = V(-1.0, 0.0, 0.0)


def _muzzle_dir(sol):
    """World direction of the right wrist emitter."""
    return unit(sol.D["socket_emitter_muzzle"] @ _MZ_AXIS)


def _muzzle_error(sol, w):
    """Angle in degrees between the muzzle and the wanted direction."""
    got = _muzzle_dir(sol)
    return math.degrees(math.acos(max(-1.0, min(1.0, float(got.dot(w))))))


def _aim_dir(pitch, yaw):
    """Root-space aim direction (pitch > 0 = down, yaw > 0 = to the left)."""
    return unit(Rz(yaw) @ Rx(pitch) @ V(0.0, -1.0, 0.0))


def _aim_forearm(w, bend=30.0, flip=False):
    """Forearm direction and dorsal direction that put the muzzle on w.

    The dorsal direction n is perpendicular to the target; the forearm f is
    tilted by the socket offset so that the muzzle (not the bone) lands on the
    target.  The elbow direction u is bend degrees off the target, on the
    outside of the line of fire, which keeps the elbow below the shoulder and
    the arm relaxed instead of locked straight.
    """
    a0, a1 = float(_A[0]), float(_A[1])
    n = unit(_RIGHT - _RIGHT.dot(w) * w)
    if flip:
        n = -n
    g = unit(np.cross(n, w))                          # in the target plane
    f = unit(a1 * w + a0 * g)                          # forearm direction
    u = unit(math.cos(math.radians(bend)) * w - math.sin(math.radians(bend)) * g)
    return f, u, n


def _arm_dirs_of(base, side):
    """Upper-arm and forearm directions of a base pose (root space)."""
    sol = PS.solve(base)
    sh = sol.P["upperarm_" + side]
    el = sol.P["lowerarm_" + side]
    wr = sol.P["hand_" + side]
    return unit(el - sh), unit(wr - el)


_LEFT_U, _LEFT_V = _arm_dirs_of(IDLE, "l")           # the ready left arm
_RIGHT_U, _RIGHT_V = _arm_dirs_of(IDLE, "r")         # the right hand guard


def _arm_dirs(pose, side, u, v, flex=0.0, dev=0.0, twist=0.0):
    """Place the wrist at shoulder + L1*u + L2*v, elbow along u.

    Same construction as clips_combat._arm_dirs but with the true bone
    lengths, so the forearm direction is exactly v (clips_combat rounds the
    lengths to 0.280 / 0.255, which tilts the forearm by about 0.3 deg).
    """
    l1, l2 = _BONE_LEN[side]
    sol = PS.solve(pose)
    sh = sol.P["upperarm_" + side]
    u = unit(u)
    v = unit(v)
    w = tuple(float(sh[i]) + l1 * u[i] + l2 * v[i] for i in range(3))
    d = unit(tuple(w[i] - float(sh[i]) for i in range(3)))
    k = float(sum(u[i] * d[i] for i in range(3)))
    pole = unit(tuple(u[i] - k * d[i] for i in range(3)))
    pose.set(**{"arm_" + side: dict(mode="ik", hand=w, space="root", pole=pole,
                                    wrist=(flex, dev, twist), rot=None)})
    return pose


def _check_hands(p, tag=""):
    """The hand frame must stay right handed (the rot field mirrors it)."""
    sol = PS.solve(p)
    for s in ("l", "r"):
        d = float(np.linalg.det(sol.D["hand_" + s]))
        if d <= 0.0:
            raise AssertionError("mirrored hand %s in %s (det=%.3f)" % (s, tag, d))


# ---------------------------------------------------------------- aim poses
# The aim is shared out over the spine (55%), the neck (30%) and the head
# (15%); the head ends up looking exactly along the aim.  The idle stance
# already carries a few degrees of spine, neck and head turn, so they are
# taken out first.

SPINE_SHARE, NECK_SHARE, HEAD_SHARE = 0.55, 0.30, 0.15

# the aim grid: (pitch key, pitch in degrees down positive, yaw in degrees)
AIM_GRID = (("down", 35.0), ("level", 0.0), ("up", -35.0))
AIM_YAWS = (("left", 60.0), ("center", 0.0), ("right", -60.0))

# the focused face is identical in all nine samples; the eyes follow because
# the head turns with the aim
FOCUS_FACE = dict(R.EXPRESSIONS["expr_focus"])


def _aim_pose(pitch, yaw, bend=30.0):
    """One aim sample: base legs, upper body turned onto the target."""
    p = IDLE.copy()
    w = _aim_dir(pitch, yaw)

    base_yaw = IDLE.pelvis_rot[1] + IDLE.spine[1] + IDLE.neck[1] + IDLE.head[1]
    base_pitch = IDLE.pelvis_rot[0] + IDLE.spine[0] + IDLE.neck[0] + IDLE.head[0]
    dy = yaw - base_yaw
    dp = pitch - base_pitch
    p.set(spine=(IDLE.spine[0] + SPINE_SHARE * dp, IDLE.spine[1] + SPINE_SHARE * dy, 0.0),
          neck=(IDLE.neck[0] + NECK_SHARE * dp, IDLE.neck[1] + NECK_SHARE * dy, 0.0),
          head=(IDLE.head[0] + HEAD_SHARE * dp, IDLE.head[1] + HEAD_SHARE * dy, 0.0),
          clav_l=(0.0, -0.6), clav_r=(0.0, 1.2))

    # the left arm keeps the base pose's shape, anchored on the moved shoulder
    _arm_dirs(p, "l", _LEFT_U, _LEFT_V, flex=IDLE["arm_l"].wrist[0])
    p["arm_l"].wrist = tuple(IDLE["arm_l"].wrist)

    # the right arm points the emitter at the target
    for flip in (False, True):
        f, u, _n = _aim_forearm(w, bend=bend, flip=flip)
        _arm_dirs(p, "r", u, f, flex=0.0, dev=0.0, twist=0.0)
        err = _muzzle_error(PS.solve(p), w)
        if err < 0.05:
            break
    if err > 0.5:
        raise AssertionError("aim solve failed: muzzle off by %.2f deg" % err)

    p.face.update(FOCUS_FACE)
    _check_hands(p, "aim")
    return p


def _register_aim():
    """Register the nine aim samples."""
    for pkey, pitch in AIM_GRID:
        for ykey, yaw in AIM_YAWS:
            cid = "aim_%s_%s" % (pkey, ykey)
            c = Clip(cid, 1.0 / 30.0, form="pose", layer="upper_body",
                     notes="calibrated aim pose: emitter on target, base legs, stable wrists and shoulders")
            c.key(0.0, _aim_pose(pitch, yaw))


_register_aim()


# ---------------------------------------------------------------- emotes
# All three emotes start and end exactly on idle_combat frame 0, keep the feet
# planted (the leg targets never move) and read on the face and the hands.


def _pose(torso=None, arm=None, face=None, fingers=None, base=None):
    """Emote pose: torso overrides, per-arm (u, v, flex, dev, twist) directions."""
    p = (base if base is not None else IDLE).copy()
    if torso:
        p.set(**torso)
    if arm:
        for side, spec in arm.items():
            flex = spec[2] if len(spec) > 2 else 0.0
            dev = spec[3] if len(spec) > 3 else 0.0
            twist = spec[4] if len(spec) > 4 else 0.0
            _arm_dirs(p, side, spec[0], spec[1], flex=flex, dev=dev, twist=twist)
    if face:
        p.face.update(face)
    if fingers:
        for side, f in fingers.items():
            p["fingers_" + side].update(f)
    _check_hands(p, "emote")
    return p


def _blink_layer(times):
    """A blink layer for an emote."""
    def layer(t, p):
        b = blink(t, times)
        p.face.update(blink_l=b, blink_r=b)
        return p
    return layer


# greet: a raised-hand two-finger wave with a nod and a warm face.
L_UP = ((0.80, -0.35, 0.48), (-0.30, 0.06, 0.95))
GREET_FACE = dict(R.EXPRESSIONS["expr_joy"], brow_up_l=0.35, brow_up_r=0.35,
                  squint_l=0.30, squint_r=0.30, jaw_open=0.10)
V_SIGN = dict(curl=0.0, thumb=0.20, thumb_opp=0.45, spread=0.25,
              index=0.0, middle=0.0, ring=0.85, pinky=0.85)

c = Clip("greet", 2.20, form="one_shot",
         notes="raised-hand two-finger wave with a nod and a warm face; feet stay planted")
c.key(0.00, IDLE.copy())
# preparation: the body straightens, the arm starts to come up
c.key(0.28, _pose(torso=dict(spine=(4.0, 10.0, 0.0), neck=(-2.0, 6.0, 0.0), head=(-2.0, 5.0, 0.0)),
                  arm={"l": ((0.62, -0.30, 0.72), (-0.26, -0.16, 0.94), 0.0, 0.0, 30.0)},
                  face=dict(GREET_FACE, lip_corner_l=0.45, lip_corner_r=0.45, jaw_open=0.18),
                  fingers={"l": dict(curl=0.35, thumb=0.30, thumb_opp=0.35)}))
# the hand is up beside the head, the fingers in a V
c.key(0.55, _pose(torso=dict(spine=(3.0, 9.0, 0.0), neck=(-3.0, 5.0, 0.0), head=(-3.0, 4.0, 0.0)),
                  arm={"l": (L_UP[0], L_UP[1], 0.0, 0.0, 45.0)},
                  face=GREET_FACE, fingers={"l": V_SIGN}))
# the wave: the wrist twists the open hand from side to side, the head nods
c.key(0.80, _pose(torso=dict(spine=(3.0, 9.0, 0.0), neck=(2.0, 5.0, 0.0), head=(4.0, 4.0, 0.0)),
                  arm={"l": (L_UP[0], L_UP[1], 0.0, 0.0, 15.0)},
                  face=dict(GREET_FACE, jaw_open=0.22), fingers={"l": V_SIGN}))
c.key(1.02, _pose(torso=dict(spine=(3.5, 9.0, 0.0), neck=(-4.0, 5.0, 0.0), head=(-5.0, 4.0, 0.0)),
                  arm={"l": (L_UP[0], L_UP[1], 0.0, 0.0, 75.0)},
                  face=dict(GREET_FACE, jaw_open=0.20), fingers={"l": V_SIGN}))
c.key(1.24, _pose(torso=dict(spine=(3.0, 9.0, 0.0), neck=(2.0, 5.0, 0.0), head=(4.0, 4.0, 0.0)),
                  arm={"l": (L_UP[0], L_UP[1], 0.0, 0.0, 15.0)},
                  face=dict(GREET_FACE, jaw_open=0.22), fingers={"l": V_SIGN}))
c.key(1.46, _pose(torso=dict(spine=(3.5, 9.0, 0.0), neck=(-4.0, 5.0, 0.0), head=(-5.0, 4.0, 0.0)),
                  arm={"l": (L_UP[0], L_UP[1], 0.0, 0.0, 75.0)},
                  face=dict(GREET_FACE, jaw_open=0.20), fingers={"l": V_SIGN}))
# recovery: the arm comes down, the face settles
c.key(1.70, _pose(torso=dict(spine=(5.0, 11.0, 0.0), neck=(-3.0, 7.0, 0.0), head=(-3.0, 5.0, 0.0)),
                  arm={"l": ((0.62, -0.30, 0.72), (-0.26, -0.16, 0.94), 0.0, 0.0, 40.0)},
                  face=dict(GREET_FACE, lip_corner_l=0.5, lip_corner_r=0.5)))
c.key(1.95, _pose(torso=dict(spine=(7.0, 13.0, 0.0), neck=(-3.5, 7.5, 0.0), head=(-3.0, 5.5, 0.0)),
                  arm={"l": (_LEFT_U, _LEFT_V, 0.0, 0.0, 60.0)},
                  face=dict(GREET_FACE, lip_corner_l=0.3, lip_corner_r=0.3)))
c.key(2.20, IDLE.copy())
c.event("EmotePeak", 1.02)
c.add_layer(_blink_layer([0.62, 1.60]))

# victory: a fist pump with a confident smile.
R_PREP = ((-0.50, -0.45, -0.74), (-0.18, -0.38, 0.90))
R_CHEST = ((-0.45, -0.45, -0.77), (-0.15, -0.35, 0.92))
R_MID = ((-0.52, -0.18, -0.21), (-0.18, -0.10, 0.97))
R_PUMP = ((-0.62, -0.12, 0.47), (-0.18, -0.06, 0.98))
FIST = dict(curl=0.95, thumb=0.70, thumb_opp=0.70)
VICTORY_FACE = dict(R.EXPRESSIONS["expr_joy"], brow_up_l=0.30, brow_up_r=0.30,
                    lip_corner_l=0.85, lip_corner_r=0.85, cheek_raise_l=0.55,
                    cheek_raise_r=0.55, squint_l=0.30, squint_r=0.30, jaw_open=0.18)

c = Clip("victory", 2.40, form="one_shot",
         notes="confident fist pump with a readable smile; feet stay planted")
c.key(0.00, IDLE.copy())
# preparation: the chest opens, the fist forms
c.key(0.26, _pose(torso=dict(pelvis=(0.0, 0.01, -0.080), spine=(4.0, 12.0, 0.0),
                              neck=(-6.0, 7.0, 0.0), head=(-6.0, 6.0, 0.0)),
                  arm={"r": R_PREP},
                  face=dict(VICTORY_FACE, jaw_open=0.10), fingers={"r": FIST}))
# the fist comes up to the chest
c.key(0.55, _pose(torso=dict(pelvis=(0.0, 0.01, -0.078), spine=(2.0, 11.0, 0.0),
                              neck=(-7.0, 6.0, 0.0), head=(-7.0, 5.0, 0.0)),
                  arm={"r": R_CHEST},
                  face=VICTORY_FACE, fingers={"r": FIST}))
# the pump: the fist goes up beside the head, the smile is at its widest
c.key(0.85, _pose(torso=dict(pelvis=(0.0, 0.012, -0.074), spine=(0.0, 10.0, 0.0),
                              neck=(-8.0, 5.0, 0.0), head=(-9.0, 4.0, 0.0)),
                  arm={"r": R_PUMP},
                  face=dict(VICTORY_FACE, jaw_open=0.26), fingers={"r": FIST}), ease="out")
# the fist comes back down
c.key(1.18, _pose(torso=dict(pelvis=(0.0, 0.012, -0.076), spine=(1.5, 11.0, 0.0),
                              neck=(-7.0, 6.0, 0.0), head=(-7.0, 5.0, 0.0)),
                  arm={"r": R_MID},
                  face=VICTORY_FACE, fingers={"r": FIST}), ease="in")
c.key(1.50, _pose(torso=dict(pelvis=(0.0, 0.01, -0.080), spine=(4.0, 12.5, 0.0),
                              neck=(-5.0, 7.5, 0.0), head=(-4.0, 6.0, 0.0)),
                  arm={"r": R_CHEST},
                  face=dict(VICTORY_FACE, jaw_open=0.08), fingers={"r": FIST}))
c.key(1.90, _pose(torso=dict(spine=(7.0, 13.5, 0.0), neck=(-4.5, 8.0, 0.0), head=(-3.5, 6.0, 0.0)),
                  arm={"r": (_RIGHT_U, _RIGHT_V)},
                  face=dict(VICTORY_FACE, lip_corner_l=0.45, lip_corner_r=0.45, jaw_open=0.0),
                  fingers={"r": dict(curl=0.70, thumb=0.50, thumb_opp=0.50)}))
c.key(2.40, IDLE.copy())
c.event("EmotePeak", 0.85)
c.add_layer(_blink_layer([0.40, 1.90]))

# defeat: a slump, a dropped head and a hand to the face.
R_FACE_UP = ((-0.347, -0.590, 0.694), (0.949, -0.076, 0.304))
DEFEAT_FACE = dict(R.EXPRESSIONS["expr_concern"], lip_corner_l=-0.55, lip_corner_r=-0.55,
                    brow_inner_up_l=0.80, brow_inner_up_r=0.80, brow_down_l=0.15,
                    brow_down_r=0.15, squint_l=0.25, squint_r=0.25, jaw_open=0.05)

c = Clip("defeat", 2.60, form="one_shot",
         notes="disappointment: the shoulders drop, the head goes down, a hand to the face")
c.key(0.00, IDLE.copy())
# preparation: the face starts to fall
c.key(0.30, _pose(torso=dict(spine=(11.0, 14.0, 0.0), neck=(-2.0, 8.0, 0.0), head=(-2.0, 6.0, 0.0)),
                  face=dict(DEFEAT_FACE, jaw_open=0.15)))
# the slump starts: the chest folds, the head follows
c.key(0.72, _pose(torso=dict(pelvis=(0.0, 0.012, -0.096), pelvis_rot=(6.0, -24.0, 0.0),
                              spine=(20.0, 13.0, 0.0), neck=(4.0, 7.0, 0.0), head=(6.0, 5.0, 0.0)),
                  arm={"r": ((-0.30, -0.45, -0.62), (-0.05, -0.55, -0.83))},
                  face=dict(DEFEAT_FACE, jaw_open=0.25)))
# the hand comes up to the face, the head hangs, the breath goes out
c.key(1.15, _pose(torso=dict(pelvis=(0.0, 0.014, -0.104), pelvis_rot=(8.0, -24.0, 0.0),
                              spine=(26.0, 12.0, 0.0), neck=(10.0, 6.0, 0.0), head=(14.0, 4.0, 0.0)),
                  arm={"r": R_FACE_UP},
                  face=dict(DEFEAT_FACE, jaw_open=0.20, squint_l=0.45, squint_r=0.45),
                  fingers={"r": dict(curl=0.35, thumb=0.30, thumb_opp=0.30)}))
# the hand stays, the shoulders settle
c.key(1.60, _pose(torso=dict(pelvis=(0.0, 0.014, -0.106), pelvis_rot=(8.0, -24.0, 0.0),
                              spine=(24.0, 12.0, 0.0), neck=(9.0, 6.0, 0.0), head=(12.0, 4.0, 0.0)),
                  arm={"r": R_FACE_UP},
                  face=dict(DEFEAT_FACE, jaw_open=0.05, squint_l=0.50, squint_r=0.50),
                  fingers={"r": dict(curl=0.30, thumb=0.25, thumb_opp=0.25)}))
# recovery: the hand lowers, the head comes back up
c.key(2.05, _pose(torso=dict(pelvis=(0.0, 0.012, -0.094), pelvis_rot=(6.0, -24.0, 0.0),
                              spine=(16.0, 13.0, 0.0), neck=(2.0, 7.0, 0.0), head=(4.0, 5.0, 0.0)),
                  arm={"r": ((-0.30, -0.45, -0.62), (-0.05, -0.55, -0.83))},
                  face=DEFEAT_FACE))
c.key(2.60, IDLE.copy())
c.event("EmotePeak", 1.15)
c.add_layer(_blink_layer([0.55, 1.85]))
