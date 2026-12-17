"""Ability clips for the MorphRig Operative: energy charge, beacon deploy, uplink.

Conventions (see CLIP_AUTHORING.md): metres, Z up, the character faces -Y,
character LEFT is +X.  Authoring rotations are (pitch, yaw, roll) degrees.
30 FPS.  Every clip here is in place (root = (0, 0, 0), root_yaw = 0).

The chains are

    idle_combat -> charge_start -> charge_hold (loop)
                                     -> charge_release -> idle_combat
                                     -> charge_cancel  -> idle_combat
    idle_combat -> uplink_start -> uplink_loop (loop)
                                     -> uplink_end    -> idle_combat
                                     -> uplink_cancel -> idle_combat
    idle_combat -> deploy -> idle_combat

The shared chain poses (CHARGE_HOLD, UPLINK_LOOP) are single objects that are
copied into every key that has to match, so the boundaries are pose equal by
construction rather than by hand tuning.

Hands are oriented with clips_combat._hand_wrist.  The absolute arm.rot field
is a left handed basis for the right hand, so it mirrors that hand; the rot
field is never used here and every pose is checked with
numpy.linalg.det(PS.solve(p).D["hand_r"]) > 0.

The charge and the uplink must not read like the channel pose (upright, right
arm extended): the charge is coiled low and gathers the hands over the belly,
the uplink stands up with the right hand at the ear and the left hand tapping
out data in front of the chest.
"""
import math

import numpy as np

import clips_combat as CB
import clips_locomotion  # noqa: F401  -- registers idle_combat
import pose as PS
from clipdef import CLIPS, Clip

# idle_combat frame 0: every one-shot in this file starts and ends here.
IDLE = CLIPS["idle_combat"].at(0.0)

L1 = 0.280                 # shoulder -> elbow
L2 = 0.255                 # elbow -> wrist


# ---------------------------------------------------------------- helpers


def _n(v):
    """Normalise a 3-vector."""
    n = math.sqrt(float(sum(float(c) * float(c) for c in v)))
    return tuple(float(c) / n for c in v) if n > 1e-9 else (0.0, 0.0, 0.0)


def _arm_to(pose, side, wrist, elbow_ref, flex=14.0):
    """Place a wrist target exactly, with the elbow in the elbow_ref direction.

    The upper arm direction is solved from the wanted wrist position, so the
    target is reached exactly and stays inside the 0.535 m arm reach (the
    solver clamps, and the checker warns when a target is out of reach).
    """
    sol = PS.solve(pose)
    sh = sol.P["upperarm_" + side]
    d = np.array([float(wrist[i]) - float(sh[i]) for i in range(3)])
    dist = float(np.linalg.norm(d))
    if dist < 1e-6:
        d = np.array([0.0, 0.0, -1.0])
        dist = 1.0
    dn = d / dist
    ca = (L1 * L1 + dist * dist - L2 * L2) / (2.0 * L1 * dist)
    ca = max(-1.0, min(1.0, ca))
    sa = math.sqrt(max(0.0, 1.0 - ca * ca))
    e = np.array(elbow_ref, dtype=float)
    e = e - float(e.dot(dn)) * dn
    n = float(np.linalg.norm(e))
    e = e / n if n > 1e-9 else np.array([0.0, 0.0, 1.0])
    u = dn * ca + e * sa
    pose.set(**{"arm_" + side: dict(mode="ik", hand=tuple(float(x) for x in wrist),
                                     space="root", pole=_n(tuple(u)),
                                     wrist=(flex, 0.0, 0.0), rot=None)})
    return pose


def _hand_at(pose, side, fingers, palm):
    """Aim a hand: the fingers point along fingers, the palm faces palm.

    The palm normal is orthogonalised against the finger direction first, so
    the requested frame is a proper rotation (the palm vector and the finger
    vector must not be parallel for the frame to be built).
    """
    f = np.array(_n(fingers), dtype=float)
    q = np.array(_n(palm), dtype=float)
    q = q - float(q.dot(f)) * f
    n = float(np.linalg.norm(q))
    if n < 1e-6:
        q = np.cross(f, np.array([1.0, 0.0, 0.0]))
        if float(np.linalg.norm(q)) < 1e-6:
            q = np.cross(f, np.array([0.0, 0.0, 1.0]))
        n = float(np.linalg.norm(q))
    q = q / n
    return CB._hand_wrist(pose, side, tuple(f), tuple(q))


def _check_hands(p, tag=""):
    """The hand frame must stay right handed (the rot field mirrors it)."""
    sol = PS.solve(p)
    for s in ("l", "r"):
        d = float(np.linalg.det(sol.D["hand_" + s]))
        if d <= 0.0:
            raise AssertionError("mirrored hand %s in %s (det=%.3f)" % (s, tag, d))


def _feet(heel_l=0.08, heel_r=0.14, pole_l=(0.24, -1.0, 0.0), pole_r=(-0.55, -1.0, 0.0)):
    """The ready stance feet: they stay planted for the whole file."""
    return (dict(foot=(0.150, -0.170, 0.0), yaw=8.0, heel_lift=heel_l, pole=pole_l),
            dict(foot=(-0.170, 0.170, 0.0), yaw=-38.0, heel_lift=heel_r, pole=pole_r))


# ---------------------------------------------------------------- charge
# The charge is a low coiled shape: the body compresses over bent knees and
# the hands cup an invisible core in front of the belly.  It has to read as
# gathering, not as the upright channel beam.

CHARGE_FACE = dict(brow_down_l=0.70, brow_down_r=0.70, squint_l=0.35, squint_r=0.35,
                   lips_press=0.45, jaw_open=0.14, eye_l_pitch=-0.18, eye_r_pitch=-0.18)
CHARGE_HARD_FACE = dict(brow_down_l=0.88, brow_down_r=0.88, squint_l=0.45, squint_r=0.45,
                        lips_press=0.62, jaw_open=0.26, eye_l_pitch=-0.22, eye_r_pitch=-0.22)


def _charge_pose(pelvis_z, spine, hand_r, hand_l, face=None, curl=0.82,
                 pelvis_rot=(6.0, -30.0, 0.0), neck=(13.0, 9.0, 0.0), head=(15.0, 7.0, 0.0),
                 heel_l=0.10, heel_r=0.20):
    """One sample of the coiled charge shape."""
    p = IDLE.copy()
    ll, lr = _feet(heel_l, heel_r)
    p.set(pelvis=(0.0, 0.030, pelvis_z), pelvis_rot=pelvis_rot, spine=spine,
          neck=neck, head=head, leg_l=ll, leg_r=lr)
    _arm_to(p, "r", hand_r, (-0.18, 0.35, -0.92), flex=18.0)
    _arm_to(p, "l", hand_l, (0.18, 0.35, -0.92), flex=18.0)
    # the palms cup the core: the fingers point up and inward, the palms face
    # inward and up.
    _hand_at(p, "r", (-0.42, -0.20, 0.88), (0.88, 0.0, 0.42))
    _hand_at(p, "l", (0.42, -0.20, 0.88), (-0.88, 0.0, 0.42))
    p["fingers_r"].update(curl=curl, thumb=0.52, thumb_opp=0.62, spread=0.25)
    p["fingers_l"].update(curl=curl, thumb=0.52, thumb_opp=0.62, spread=0.25)
    if face:
        p.face.update(face)
    _check_hands(p, "charge")
    return p


# the full charge, coiled as low as it goes: this is the shared loop pose.
CHARGE_HOLD = _charge_pose(-0.150, (19.0, 13.0, 0.0), (0.115, -0.215, 1.015),
                            (-0.115, -0.215, 1.015), face=CHARGE_FACE)


# ---------------------------------------------------------------- uplink
# The uplink is a comms pose: the body stands up out of the ready stance,
# the right hand is pressed to the ear and the left hand taps out data in
# front of the chest.  The feet stay planted.

UPLINK_FACE = dict(brow_up_l=0.18, brow_up_r=0.18, squint_l=0.12, squint_r=0.12,
                    lips_press=0.18, jaw_open=0.16, eye_l_pitch=-0.08, eye_r_pitch=-0.08)


def _uplink_pose(pelvis_z, head_roll, tap, face=None, head_yaw=4.0,
                 spine=(5.0, 7.0, 0.0), neck=(-3.0, 5.0, 0.0)):
    """One sample of the uplink gesture."""
    p = IDLE.copy()
    ll, lr = _feet(0.05, 0.13)
    p.set(pelvis=(0.0, 0.010, pelvis_z), pelvis_rot=(3.0, -16.0, 0.0),
          spine=spine, neck=neck, head=(-2.0, head_yaw, head_roll), leg_l=ll, leg_r=lr)
    # the right hand cups the right ear
    _arm_to(p, "r", (-0.125, -0.005, 1.545), (-0.42, 0.28, -0.86), flex=30.0)
    _hand_at(p, "r", (0.42, -0.25, 0.87), (0.95, 0.0, 0.31))
    # the left hand types on a virtual console in front of the chest
    _arm_to(p, "l", (0.150, -0.225, 1.140), (0.26, 0.12, -0.96), flex=34.0)
    _hand_at(p, "l", (0.10, -0.68, -0.72), (0.55, 0.40, -0.73))
    p["fingers_r"].update(curl=0.55, thumb=0.35, thumb_opp=0.30)
    p["fingers_l"].update(curl=0.62, thumb=0.30, thumb_opp=0.20, spread=0.20)
    # the index finger of the left hand does the tapping
    p["fingers_l"].update(index=tap, index_01=tap * 0.55)
    if face:
        p.face.update(face)
    _check_hands(p, "uplink")
    return p


# the shared uplink loop pose (also the start/end boundary pose).
UPLINK_LOOP = _uplink_pose(-0.062, -6.0, 0.10, face=UPLINK_FACE)


# ---------------------------------------------------------------- charge_start
# The wind up: the body compresses over bent knees and the hands close
# # around the core that is being gathered.  It ends on the charge_hold pose.

c = Clip("charge_start", 0.60, form="one_shot",
         notes="charge start: the body compresses and the hands close around the gathering core")
c.key(0.000, IDLE.copy())
c.key(0.120, _charge_pose(-0.100, (14.0, 12.0, 0.0), (0.120, -0.200, 1.050),
                         (-0.120, -0.200, 1.050), curl=0.34,
                         face=dict(CHARGE_FACE, brow_down_l=0.45, brow_down_r=0.45,
                                   brow_up_l=0.20, brow_up_r=0.20, jaw_open=0.05)),
      ease="out")
c.key(0.260, _charge_pose(-0.132, (17.0, 13.0, 0.0), (0.100, -0.215, 1.030),
                         (-0.100, -0.215, 1.030), curl=0.62,
                         face=dict(CHARGE_FACE, squint_l=0.45, squint_r=0.45)),
      ease="in")
c.key(0.420, _charge_pose(-0.147, (18.5, 13.0, 0.0), (0.095, -0.215, 1.020),
                         (-0.095, -0.215, 1.020), curl=0.78, face=CHARGE_HARD_FACE))
c.key(0.600, CHARGE_HOLD.copy())
c.event("ChargeStart", 0.120)


# ---------------------------------------------------------------- charge_hold
# The loop: the charge is held at full, but the body keeps breathing, the
# # weight shifts and the hands tighten.  The micro motion is baked into the
# # keys (a procedural layer would break the loop closure).

c = Clip("charge_hold", 1.00, form="loop",
         notes="charge hold loop: the core is held full, the body breathes and trembles")
c.key(0.000, CHARGE_HOLD.copy())
c.key(0.250, _charge_pose(-0.144, (18.2, 13.0, 0.0), (0.118, -0.212, 1.020),
                          (-0.118, -0.212, 1.020), curl=0.84,
                          face=dict(CHARGE_FACE, jaw_open=0.10)))
c.key(0.500, _charge_pose(-0.156, (19.6, 13.0, 0.0), (0.112, -0.218, 1.008),
                          (-0.112, -0.218, 1.008), curl=0.86,
                          face=dict(CHARGE_FACE, jaw_open=0.22, squint_l=0.42, squint_r=0.42)))
c.key(0.750, _charge_pose(-0.148, (18.8, 13.2, 0.0), (0.116, -0.213, 1.016),
                          (-0.116, -0.213, 1.016), curl=0.83,
                          head=(16.0, 7.5, 0.0),
                          face=dict(CHARGE_FACE, brow_down_l=0.62, brow_down_r=0.62)))
c.finish()
c.event("ChargeFull", 0.000)


# ---------------------------------------------------------------- charge_release
# The stored charge is thrown: the body uncoils, the hands drive forward and
# # the weight transfers onto the front foot.


def _release_pose(pelvis, pelvis_rot, spine, neck, head, wrist_r, wrist_l,
                   face, curl=0.12, heel_l=0.08, heel_r=0.26, spread=0.30):
    """The release shape: the hands push forward, the palms up."""
    p = IDLE.copy()
    ll, lr = _feet(heel_l, heel_r)
    p.set(pelvis=pelvis, pelvis_rot=pelvis_rot, spine=spine, neck=neck, head=head,
          leg_l=ll, leg_r=lr)
    _arm_to(p, "r", wrist_r, (-0.30, 0.30, -0.90), flex=14.0)
    _arm_to(p, "l", wrist_l, (0.30, 0.30, -0.90), flex=14.0)
    _hand_at(p, "r", (-0.10, -0.99, -0.12), (0.10, -0.14, 0.98))
    _hand_at(p, "l", (0.10, -0.99, -0.12), (-0.10, -0.14, 0.98))
    p["fingers_r"].update(curl=curl, thumb=0.20, thumb_opp=0.15, spread=spread)
    p["fingers_l"].update(curl=curl, thumb=0.20, thumb_opp=0.15, spread=spread)
    p.face.update(face)
    _check_hands(p, "release")
    return p


RELEASE_FACE = dict(brow_down_l=0.55, brow_down_r=0.55, squint_l=0.45, squint_r=0.45,
                     lips_press=0.30, jaw_open=0.42, brow_up_l=0.30, brow_up_r=0.30)

c = Clip("charge_release", 0.72, form="one_shot",
         notes="charge release: the coil uncoils, the hands drive the energy forward, the weight shifts")
c.key(0.000, CHARGE_HOLD.copy())
c.key(0.120, _charge_pose(-0.163, (21.0, 14.0, 0.0), (0.100, -0.205, 1.000),
                          (-0.100, -0.205, 1.000), curl=0.95, face=CHARGE_HARD_FACE),
      ease="in")
c.key(0.260, _release_pose((0.015, 0.010, -0.115), (5.0, -26.0, 0.0), (4.0, 16.0, 0.0),
                           (-6.0, 9.0, 0.0), (-5.0, 7.0, 0.0),
                           (0.080, -0.320, 1.020), (-0.130, -0.260, 1.030),
                           RELEASE_FACE), ease="in")
c.key(0.420, _release_pose((0.030, 0.005, -0.090), (5.0, -24.0, 0.0), (0.0, 18.0, 0.0),
                           (-7.0, 8.0, 0.0), (-6.0, 6.0, 0.0),
                           (0.070, -0.320, 1.030), (-0.120, -0.270, 1.045),
                           dict(RELEASE_FACE, squint_l=0.50, squint_r=0.50),
                           curl=0.08, heel_r=0.30), ease="out")
c.key(0.580, _release_pose((0.010, 0.010, -0.100), (4.5, -25.0, 0.0), (7.0, 14.0, 0.0),
                           (-5.0, 8.0, 0.0), (-4.0, 6.0, 0.0),
                           (0.010, -0.250, 1.060), (-0.080, -0.240, 1.070),
                           dict(RELEASE_FACE, jaw_open=0.18, brow_up_l=0.10, brow_up_r=0.10),
                           curl=0.35, heel_r=0.20), ease="out")
c.key(0.720, IDLE.copy())
c.event("ChargeRelease", 0.260)


# ---------------------------------------------------------------- charge_cancel
# The charge is let go of harmlessly: the hands open, the body comes back up
# # and the operative is back in control.


def _cancel_pose(pelvis, pelvis_rot, spine, neck, head, wrist_r, wrist_l, face,
                 curl=0.20, heel_l=0.08, heel_r=0.18):
    """The cancel shape: the hands open and drop back to the guard."""
    p = IDLE.copy()
    ll, lr = _feet(heel_l, heel_r)
    p.set(pelvis=pelvis, pelvis_rot=pelvis_rot, spine=spine, neck=neck, head=head,
          leg_l=ll, leg_r=lr)
    _arm_to(p, "r", wrist_r, (-0.30, 0.35, -0.88), flex=16.0)
    _arm_to(p, "l", wrist_l, (0.30, 0.35, -0.88), flex=16.0)
    _hand_at(p, "r", (0.05, -0.75, -0.66), (0.30, -0.10, -0.95))
    _hand_at(p, "l", (-0.05, -0.75, -0.66), (-0.30, -0.10, -0.95))
    p["fingers_r"].update(curl=curl, thumb=0.30, thumb_opp=0.25, spread=0.55)
    p["fingers_l"].update(curl=curl, thumb=0.30, thumb_opp=0.25, spread=0.55)
    p.face.update(face)
    _check_hands(p, "cancel")
    return p


CANCEL_FACE = dict(brow_down_l=0.18, brow_down_r=0.18, brow_up_l=0.28, brow_up_r=0.28,
                    squint_l=0.10, squint_r=0.10, lips_press=0.10, jaw_open=0.22)

c = Clip("charge_cancel", 0.42, form="one_shot",
         notes="charge cancel: the stored charge is let go, the hands open and the guard is recovered")
c.key(0.000, CHARGE_HOLD.copy())
c.key(0.090, _cancel_pose((0.0, 0.028, -0.128), (5.0, -28.0, 0.0), (15.0, 12.0, 0.0),
                           (10.0, 8.0, 0.0), (12.0, 6.0, 0.0),
                           (0.150, -0.170, 0.975), (-0.150, -0.170, 0.975),
                           dict(CANCEL_FACE, jaw_open=0.30), curl=0.10), ease="out")
c.key(0.240, _cancel_pose((0.0, 0.015, -0.095), (4.5, -26.0, 0.0), (10.0, 12.0, 0.0),
                           (4.0, 8.0, 0.0), (5.0, 6.0, 0.0),
                           (-0.180, -0.180, 1.060), (0.150, -0.270, 1.150),
                           CANCEL_FACE, curl=0.30), ease="out")
c.key(0.420, IDLE.copy())
c.event("ChargeCancel", 0.080)


# ---------------------------------------------------------------- uplink_start
# The body stands up out of the ready stance, the right hand goes to the ear
# and the left hand comes up to the console.  It ends on the uplink_loop pose.


def _uplink_free(pelvis_z, spine, neck, head, wrist_r, wrist_l, face,
                 rf=(0.42, -0.25, 0.87), rp=(0.95, 0.0, 0.31),
                 lf=(0.10, -0.68, -0.72), lp=(0.55, 0.40, -0.73), tap=0.10,
                 heel_l=0.05, heel_r=0.13):
    """The uplink gesture with free hand targets."""
    p = IDLE.copy()
    ll, lr = _feet(heel_l, heel_r)
    p.set(pelvis=(0.0, 0.010, pelvis_z), pelvis_rot=(3.0, -16.0, 0.0),
          spine=spine, neck=neck, head=head, leg_l=ll, leg_r=lr)
    _arm_to(p, "r", wrist_r, (-0.42, 0.28, -0.86), flex=30.0)
    _hand_at(p, "r", rf, rp)
    _arm_to(p, "l", wrist_l, (0.26, 0.12, -0.96), flex=34.0)
    _hand_at(p, "l", lf, lp)
    p["fingers_r"].update(curl=0.55, thumb=0.35, thumb_opp=0.30)
    p["fingers_l"].update(curl=0.62, thumb=0.30, thumb_opp=0.20, spread=0.20,
                          index=tap, index_01=tap * 0.55)
    p.face.update(face)
    _check_hands(p, "uplink free")
    return p


c = Clip("uplink_start", 0.50, form="one_shot",
         notes="uplink start: the body straightens, the right hand goes to the ear, the left hand starts tapping")
c.key(0.000, IDLE.copy())
c.key(0.120, _uplink_free(-0.078, (6.5, 8.0, 0.0), (2.0, 6.0, 0.0), (-1.0, 4.0, -2.0),
                          (-0.090, -0.120, 1.330), (0.165, -0.255, 1.125),
                          dict(UPLINK_FACE, brow_up_l=0.10, brow_up_r=0.10), tap=0.05))
c.key(0.260, _uplink_free(-0.066, (5.5, 7.5, 0.0), (0.0, 5.5, 0.0), (-2.0, 4.0, -5.0),
                          (-0.115, -0.050, 1.480), (0.155, -0.245, 1.140),
                          UPLINK_FACE, tap=0.35))
c.key(0.380, _uplink_free(-0.063, (5.0, 7.0, 0.0), (-2.0, 5.0, 0.0), (-2.0, 4.0, -6.0),
                          (-0.125, -0.015, 1.535), (0.152, -0.228, 1.142),
                          UPLINK_FACE, tap=0.10))
c.key(0.500, UPLINK_LOOP.copy())
c.event("UplinkStart", 0.160)


# ---------------------------------------------------------------- uplink_loop
# The comms pose is held: the body breathes, the head shifts, the index
# finger keeps tapping out the message.

c = Clip("uplink_loop", 1.40, form="loop",
         notes="uplink loop: the comms pose is held, the index finger taps, the body breathes")
c.key(0.000, UPLINK_LOOP.copy())
c.key(0.350, _uplink_pose(-0.058, -5.0, 0.55,
                          face=dict(UPLINK_FACE, eye_l_yaw=0.06, eye_r_yaw=0.06)))
c.key(0.700, _uplink_pose(-0.066, -7.0, 0.05,
                          face=dict(UPLINK_FACE, jaw_open=0.22, eye_l_pitch=-0.12,
                                    eye_r_pitch=-0.12)))
c.key(1.050, _uplink_pose(-0.060, -5.5, 0.40,
                          face=dict(UPLINK_FACE, brow_up_l=0.26, brow_up_r=0.26)))
c.finish()


# ---------------------------------------------------------------- uplink_end
# The message went through: the hand comes off the ear, the head nods and
# the operative is back on control.  The blink that follows is a separate
# clip.

c = Clip("uplink_end", 0.40, form="one_shot",
         notes="uplink end: the hand comes off the ear, the head nods, the call is answered")
c.key(0.000, UPLINK_LOOP.copy())
c.key(0.090, _uplink_free(-0.068, (5.0, 7.0, 0.0), (-4.0, 5.0, 0.0), (-8.0, 4.0, -2.0),
                          (-0.142, -0.030, 1.430), (0.158, -0.240, 1.130),
                          dict(UPLINK_FACE, brow_up_l=0.34, brow_up_r=0.34,
                               lip_corner_l=0.22, lip_corner_r=0.22, jaw_open=0.08),
                          rf=(0.10, -0.80, -0.59), rp=(0.32, -0.10, -0.94), tap=0.05))
c.key(0.200, _uplink_free(-0.076, (7.0, 9.0, 0.0), (-2.0, 7.0, 0.0), (-4.0, 6.0, -1.0),
                          (-0.210, -0.100, 1.230), (0.168, -0.285, 1.140),
                          dict(UPLINK_FACE, brow_up_l=0.22, brow_up_r=0.22), tap=0.0))
c.key(0.400, IDLE.copy())
c.event("UplinkEnd", 0.080)


# ---------------------------------------------------------------- uplink_cancel
# The call is interrupted: the hand is pulled off the ear, the head shakes it
# off and the operative is clean back in control.

c = Clip("uplink_cancel", 0.40, form="one_shot",
         notes="uplink cancel: the hand is pulled off the ear, the head shakes it off, control returns")
c.key(0.000, UPLINK_LOOP.copy())
c.key(0.070, _uplink_free(-0.066, (5.0, 7.0, 0.0), (0.0, 5.0, 0.0), (-3.0, -6.0, -4.0),
                          (-0.155, 0.000, 1.470), (0.155, -0.238, 1.140),
                          dict(UPLINK_FACE, brow_down_l=0.55, brow_down_r=0.55,
                               squint_l=0.28, squint_r=0.28, jaw_open=0.18),
                          rf=(0.22, -0.62, -0.75), rp=(0.78, 0.05, 0.62), tap=0.0))
c.key(0.200, _uplink_free(-0.078, (7.0, 10.0, 0.0), (-3.0, 7.0, 0.0), (-4.0, 6.0, -1.0),
                          (-0.245, -0.120, 1.180), (0.155, -0.295, 1.110),
                          dict(UPLINK_FACE, brow_down_l=0.35, brow_down_r=0.35), tap=0.0))
c.key(0.400, IDLE.copy())
c.event("UplinkCancel", 0.060)



# ---------------------------------------------------------------- deploy
# The beacon is taken out of the left-hip dock, carried in front of the
# operative and set down on the ground in front of the feet.  The hand really
# reaches the dock socket (socket_beacon_dock) and the prop is handed over to
# the world at the release, so the beacon never jumps.

DEPLOY_FACE = dict(brow_down_l=0.40, brow_down_r=0.40, squint_l=0.22, squint_r=0.22,
                   lips_press=0.28, jaw_open=0.10, eye_l_pitch=-0.22, eye_r_pitch=-0.22)

# the beacon rests on the ground in front of the feet: this is the palm
# position of the place key (the prop origin is the palm socket), so the hand
# over is continuous in position.
BEACON_POS = (0.130, -0.416, 0.000)
# the yaw is -90 deg, so the world orientation of the prop matches the one it
# has in the hand at the release (the prop roll axis is the hand X axis).
BEACON_YAW = -90.0


def _deploy_pose(pelvis, pelvis_rot, spine, neck, head, wrist_l, elbow_l,
                 wrist_r, elbow_r, lf, lp, r_wrist=(-10.0, 0.0, -70.0),
                 beacon="dock", beacon_pos=None, beacon_yaw=0.0, face=None,
                 curl_l=0.35, curl_r=0.45, heel_l=0.08, heel_r=0.16,
                 pole_l=(0.24, -1.0, 0.0), pole_r=(-0.55, -1.0, 0.0)):
    """One key of the deploy."""
    p = IDLE.copy()
    ll, lr = _feet(heel_l, heel_r, pole_l, pole_r)
    p.set(pelvis=pelvis, pelvis_rot=pelvis_rot, spine=spine, neck=neck, head=head,
          leg_l=ll, leg_r=lr)
    _arm_to(p, "l", wrist_l, elbow_l, flex=16.0)
    _hand_at(p, "l", lf, lp)
    _arm_to(p, "r", wrist_r, elbow_r, flex=16.0)
    p["arm_r"].wrist = tuple(float(v) for v in r_wrist)
    p["fingers_l"].update(curl=curl_l, thumb=0.42, thumb_opp=0.50, spread=0.20)
    p["fingers_r"].update(curl=curl_r, thumb=0.38, thumb_opp=0.32)
    p.set(beacon=beacon, beacon_pos=beacon_pos, beacon_yaw=beacon_yaw)
    p.face.update(face if face is not None else DEPLOY_FACE)
    _check_hands(p, "deploy")
    return p


def _dock_pose(beacon="dock"):
    """The left hand closed on the beacon in the left-hip dock."""
    p = IDLE.copy()
    ll, lr = _feet(0.08, 0.16)
    p.set(pelvis=(0.0, 0.025, -0.185), pelvis_rot=(10.0, -20.0, 0.0),
          spine=(32.0, 12.0, 0.0), neck=(16.0, 7.0, 0.0), head=(16.0, 6.0, 0.0),
          leg_l=ll, leg_r=lr)
    dock = PS.solve(p).P["socket_beacon_dock"]
    # the palm socket sits 7 cm below the wrist when the fingers point down
    wrist = (float(dock[0]), float(dock[1]) + 0.016, float(dock[2]) + 0.070)
    _arm_to(p, "l", wrist, (0.38, 0.28, -0.88), flex=16.0)
    _hand_at(p, "l", (0.0, 0.0, -1.0), (0.0, -1.0, 0.0))
    _arm_to(p, "r", (-0.255, -0.150, 1.060), (-0.50, 0.35, -0.80), flex=16.0)
    p["arm_r"].wrist = (-10.0, 0.0, -70.0)
    p["fingers_l"].update(curl=0.45, thumb=0.45, thumb_opp=0.55)
    p["fingers_r"].update(curl=0.50, thumb=0.40, thumb_opp=0.35)
    p.set(beacon=beacon)
    p.face.update(DEPLOY_FACE)
    _check_hands(p, "deploy dock")
    return p


def _place_pose(beacon="hand_l", beacon_pos=None, beacon_yaw=0.0):
    """The deep crouch: the beacon is set down on the ground in front of the feet."""
    p = IDLE.copy()
    ll = dict(foot=(0.150, -0.170, 0.0), yaw=8.0, heel_lift=0.06, pole=(0.05, -0.95, 0.30))
    lr = dict(foot=(-0.170, 0.170, 0.0), yaw=-38.0, heel_lift=0.20, pole=(-0.02, -0.99, 0.15))
    p.set(pelvis=(0.0, 0.035, -0.545), pelvis_rot=(25.0, -12.0, 0.0),
          spine=(85.0, 4.0, 0.0), neck=(10.0, 2.0, 0.0), head=(8.0, 2.0, 0.0),
          leg_l=ll, leg_r=lr)
    # the grip is the natural one for setting a small object down: the palm is
    # flat just above the ground and the fingers point forward and slightly
    # down.  The prop origin is the palm socket, so the beacon base sits on
    # the ground exactly where the palm is.
    _arm_to(p, "l", (0.130, -0.348, 0.023), (0.21, 0.30, -0.93), flex=14.0)
    _hand_at(p, "l", (0.0, -0.995, -0.105), (0.0, 0.105, -0.995))
    # the right hand braces on the right knee
    knee = PS.solve(p).P["calf_r"]
    _arm_to(p, "r", (float(knee[0]) + 0.030, float(knee[1]) + 0.040, float(knee[2]) + 0.070),
            (-0.40, 0.40, -0.82), flex=18.0)
    p["arm_r"].wrist = (34.0, 0.0, -62.0)
    # the fingers lie flat on the ground: a curled finger would dig into it
    p["fingers_l"].update(curl=0.0, thumb=0.10, thumb_opp=-1.0, spread=0.10)
    p["fingers_r"].update(curl=0.55, thumb=0.38, thumb_opp=0.32)
    p.set(beacon=beacon, beacon_pos=beacon_pos, beacon_yaw=beacon_yaw)
    p.face.update(DEPLOY_FACE)
    _check_hands(p, "deploy place")
    return p


c = Clip("deploy", 1.50, form="one_shot",
         notes="deploy: the beacon is taken from the hip dock, carried forward and set down on the ground")

# idle
c.key(0.000, IDLE.copy())

# preparation: the body folds down and the left hand goes to the hip dock
c.key(0.140, _deploy_pose((-0.005, 0.020, -0.085), (6.0, -22.0, 0.0), (16.0, 13.0, 0.0),
                           (10.0, 8.0, 0.0), (12.0, 7.0, 0.0),
                           (0.095, -0.120, 1.060), (0.45, 0.15, -0.85),
                           (-0.265, -0.165, 1.095), (-0.50, 0.35, -0.80),
                           (0.0, 0.0, -1.0), (0.0, -1.0, 0.0),
                           curl_l=0.30, curl_r=0.45))

# the hand is on the beacon; the prop changes hands at 0.30
c.key(0.300 - 1.0 / 60.0, _dock_pose(beacon="dock"))
c.key(0.300 + 1.0 / 60.0, _dock_pose(beacon="hand_l"))

# the beacon is lifted out of the dock and swung forward
c.key(0.460, _deploy_pose((0.0, 0.030, -0.225), (13.0, -18.0, 0.0), (44.0, 9.0, 0.0),
                           (14.0, 5.0, 0.0), (14.0, 4.0, 0.0),
                           (0.175, -0.190, 1.000), (0.55, 0.10, -0.80),
                           (-0.250, -0.120, 1.030), (-0.50, 0.35, -0.80),
                           (0.05, -0.35, -0.94), (0.25, -0.45, -0.86),
                           beacon="hand_l", curl_l=0.42, curl_r=0.45))

# carried down and forward towards the ground
c.key(0.660, _deploy_pose((0.0, 0.030, -0.370), (19.0, -15.0, 0.0), (66.0, 6.0, 0.0),
                           (12.0, 3.0, 0.0), (12.0, 3.0, 0.0),
                           (0.175, -0.300, 0.520), (0.45, -0.05, -0.75),
                           (-0.230, -0.140, 0.880), (-0.50, 0.35, -0.80),
                           (0.05, -0.35, -0.94), (0.25, -0.45, -0.86),
                           beacon="hand_l", curl_l=0.42, curl_r=0.45))

# the beacon is set down: the prop leaves the hand at 0.86
c.key(0.860 - 1.0 / 60.0, _place_pose(beacon="hand_l"))
c.key(0.860 + 1.0 / 60.0, _place_pose(beacon="world", beacon_pos=BEACON_POS,
                                     beacon_yaw=BEACON_YAW))

# the hand lets go and withdraws
c.key(0.980, _deploy_pose((0.0, 0.035, -0.505), (23.0, -13.0, 0.0), (80.0, 4.0, 0.0),
                           (10.0, 2.0, 0.0), (9.0, 2.0, 0.0),
                           (0.140, -0.385, 0.170), (0.25, 0.20, -0.95),
                           (-0.200, -0.250, 0.400), (-0.45, 0.38, -0.80),
                           (0.0, -0.95, -0.31), (0.0, 0.31, -0.95),
                           beacon="world", beacon_pos=BEACON_POS, beacon_yaw=BEACON_YAW,
                           curl_l=0.10, curl_r=0.45,
                           pole_l=(0.05, -0.95, 0.30), pole_r=(-0.02, -0.99, 0.15)))

# the operative comes back up
c.key(1.180, _deploy_pose((0.0, 0.030, -0.320), (16.0, -16.0, 0.0), (55.0, 7.0, 0.0),
                           (10.0, 5.0, 0.0), (9.0, 4.0, 0.0),
                           (0.160, -0.300, 0.620), (0.35, 0.05, -0.90),
                           (-0.235, -0.170, 0.900), (-0.50, 0.35, -0.80),
                           (0.05, -0.45, -0.89), (0.20, -0.50, -0.84),
                           beacon="world", beacon_pos=BEACON_POS, beacon_yaw=BEACON_YAW,
                           curl_l=0.25, curl_r=0.45))
c.key(1.340, _deploy_pose((0.0, 0.015, -0.120), (8.0, -22.0, 0.0), (20.0, 12.0, 0.0),
                           (2.0, 8.0, 0.0), (-1.0, 6.0, 0.0),
                           (0.175, -0.300, 0.960), (0.30, 0.10, -0.94),
                           (-0.260, -0.160, 1.070), (-0.50, 0.35, -0.80),
                           (0.05, -0.55, -0.83), (0.25, -0.45, -0.86),
                           beacon="world", beacon_pos=BEACON_POS, beacon_yaw=BEACON_YAW,
                           curl_l=0.35, curl_r=0.45))
c.key(1.500, IDLE.copy())

c.event("DeployAttach", 0.300)
c.event("DeployRelease", 0.860)

