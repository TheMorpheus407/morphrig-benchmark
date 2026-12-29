"""Shared key poses (character space, metres / degrees)."""
from anim_core import merge

ANKLE = 0.088


def hand(pos, dir=(0, -0.1, -1), palm=(-1, 0, 0), space="chest", elbow=None):
    d = dict(pos=pos, dir=dir, palm=palm, space=space)
    if elbow is not None:
        d["elbow"] = elbow
    return d


def foot(pos, yaw=0.0, pitch=0.0, roll=0.0, bank=0.0, toe=0.0, knee=None):
    d = dict(pos=pos, yaw=yaw, pitch=pitch, roll=roll, bank=bank, toe=toe)
    if knee is not None:
        d["knee"] = knee
    return d


# relaxed standing: soft knees, arms hanging with a slight bend, palms to the thighs
RELAXED = dict(
    pelvis=(0.008, 0.0, -0.012), pelvis_rot=(0, 0, -0.8), spine=(1.0, 0, 0.6), chest=(-0.5, 0, 0.4),
    neck=(1.0, 0, 0), head=(-1.0, 0, -0.4),
    hand_l=hand((0.243, -0.025, 0.910), (0.04, -0.16, -1), (-1, 0.15, 0), elbow=(0.5, 0.8, -0.1)),
    hand_r=hand((-0.243, -0.020, 0.912), (-0.04, -0.14, -1), (1, 0.15, 0), elbow=(-0.5, 0.8, -0.1)),
    foot_l=foot((0.108, 0.010, ANKLE), yaw=7), foot_r=foot((-0.112, 0.035, ANKLE), yaw=-10),
    fingers_l=dict(curl=0.22, spread=0.0, pinky=0.10, ring=0.05),
    fingers_r=dict(curl=0.20, pinky=0.08),
)

# combat ready: staggered stance, lowered centre of mass, free hands up
COMBAT = merge(RELAXED, dict(
    pelvis=(0.0, 0.015, -0.075), pelvis_rot=(5, -14, 0), spine=(8, 4, 0), chest=(4, 6, 0),
    neck=(-4, 2, 0), head=(-6, 8, 0),
    hand_l=hand((0.145, -0.345, 1.245), (-0.25, -0.75, 0.55), (-0.85, -0.2, -0.4), elbow=(0.7, 0.3, -0.8)),
    hand_r=hand((-0.205, -0.215, 1.170), (0.25, -0.85, 0.35), (0.8, -0.1, -0.5), elbow=(-0.8, 0.5, -0.6)),
    foot_l=foot((0.150, -0.165, ANKLE), yaw=4), foot_r=foot((-0.165, 0.185, ANKLE), yaw=-38),
    fingers_l=dict(curl=0.32, index=-0.05, pinky=0.12, spread=0.15),
    fingers_r=dict(curl=0.45, pinky=0.15),
    face={"exp_focus": 0.8},
))

# injured but alert
WOUNDED = merge(RELAXED, dict(
    pelvis=(0.028, 0.02, -0.055), pelvis_rot=(6, 4, 4), spine=(16, -4, -7), chest=(6, -2, -4),
    neck=(-6, 0, 3), head=(-9, 2, 5), clav_r=(-4, 6), clav_l=(3, 4),
    hand_l=hand((-0.040, -0.150, 1.090), (-0.9, -0.1, -0.35), (0.1, 0.95, 0.1), elbow=(0.9, 0.2, -0.3)),
    hand_r=hand((-0.250, -0.045, 0.880), (0.05, -0.2, -1), (1, 0.2, 0), elbow=(-0.5, 0.8, 0)),
    foot_l=foot((0.115, -0.02, ANKLE), yaw=12), foot_r=foot((-0.135, 0.11, 0.093), yaw=-22, roll=14),
    fingers_l=dict(curl=0.30, spread=0.3), fingers_r=dict(curl=0.38),
    face={"exp_pain": 0.45, "exp_concern": 0.25},
))
