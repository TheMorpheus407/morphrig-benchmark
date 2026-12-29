"""Clip description and the helpers shared by the animation modules."""
import math
from mathutils import Vector, Matrix

from mg_params import J, FPS
from mg_skeleton import mx
from anim_core import rot, merge
from anim_poses import ANKLE

# heel / ball / toe pivots relative to the flat-foot ankle position (see mg_rig reverse foot)
HEEL = Vector((0.0, 0.050, -ANKLE))
BALL = Vector((J["ball"].x - J["foot"].x, J["ball"].y - J["foot"].y, -ANKLE))
TOE = Vector((BALL.x, J["toe_end"].y - 0.01 - J["foot"].y, -ANKLE))
LEG_MAX = ((J["calf"] - J["thigh"]).length + (J["foot"] - J["calf"]).length) * 0.995


class Clip:
    def __init__(self, cid, frames, form="one_shot", root="in_place", layer="full_body", entry="ready",
                 exit="ready", notes=""):
        self.id = cid
        self.frames = int(frames)
        self.form = form
        self.root = root
        self.layer = layer
        self.entry = entry
        self.exit = exit
        self.notes = notes
        self.keys = []
        self.events = []
        self.contacts = {"l": [], "r": []}
        self.speed = 0.0              # nominal travel speed, cm/s
        self.direction = 0.0          # travel direction, degrees from forward toward the left
        self.travel = None            # frame -> (x, y, yaw): nominal actor motion applied by the host
        self.decimate = False
        self.blinks = True
        self.ground = False           # floor poses: pelvis height is adjusted so the body rests on the floor
        self.interrupt = "any higher priority"
        self.pony = "simulate"
        self.air_drag = (0.0, 0.0)

    def key(self, frame, pose, ease=None):
        self.keys.append((int(round(frame)), pose, ease))
        return self

    def event(self, frame, name):
        self.events.append((int(round(frame)), name))
        return self

    def planted(self, side, f0, f1):
        f0, f1 = max(0, int(round(f0))), min(self.frames, int(round(f1)))
        if f1 > f0:
            self.contacts[side].append((f0, f1))
        return self

    def feet_planted(self, f0=0, f1=None):
        f1 = self.frames if f1 is None else f1
        self.planted("l", f0, f1)
        self.planted("r", f0, f1)
        return self

    @property
    def duration(self):
        return self.frames / FPS


def sstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a))) if b != a else (0.0 if x < a else 1.0)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def lerp3(a, b, t):
    return tuple(lerp(x, y, t) for x, y in zip(a, b))


def ankle_position(ctrl, yaw, pitch, roll, bank=0.0):
    """World ankle position produced by the reverse-foot rig."""
    off = Vector((0, 0, 0))

    def about(v, pivot, deg):
        return pivot + rot(deg, 0, 0) @ (v - pivot)

    if roll < 0:
        off = about(off, HEEL, roll)
    else:
        off = about(off, BALL, min(roll, 40.0))
        if roll > 40:
            off = about(off, TOE, roll - 40.0)
    return Vector(ctrl) + rot(pitch, yaw, bank) @ off


def pelvis_fit(pose, margin=0.0):
    """Lower the pelvis of a pose until both legs can reach their IK targets."""
    pel = Vector(pose.get("pelvis", (0, 0, 0)))
    pr = rot(*pose.get("pelvis_rot", (0, 0, 0)))
    pj = J["pelvis"]
    need = 0.0
    for side in ("l", "r"):
        f = pose.get("foot_" + side)
        if not f:
            continue
        hip = pj + pel + pr @ (mx(J["thigh"], side) - pj)
        ank = ankle_position(f["pos"], f.get("yaw", 0.0), f.get("pitch", 0.0), f.get("roll", 0.0),
                             f.get("bank", 0.0))
        d = hip - ank
        h2 = d.x * d.x + d.y * d.y
        L = LEG_MAX - margin
        if h2 < L * L:
            zmax = math.sqrt(L * L - h2)
            need = max(need, d.z - zmax)
    return need
