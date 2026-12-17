"""Clip definition language (pure Python).

A Clip is a list of key poses (interpolated with the pose blender), an optional
procedural layer fn(t, pose) and event markers.  Clips register themselves in
CLIPS; the bake/export tools read that registry.

    c = Clip("idle_relaxed", 3.0, form="loop")
    c.key(0.0, pelvis=(0, 0, -0.02), spine=(2, 0, 0))
    c.key(1.5, pelvis=(0.01, 0, -0.03))
    c.key(3.0)                       # inherits the previous key
    c.event("FootContactL", 0.4)
    c.layer(lambda t, p: p.set(pelvis=(p.pelvis[0], p.pelvis[1], p.pelvis[2] + 0.004 * math.sin(t))))
"""
import math

from pose import Pose, blend, normalize_pose

FPS = 30
CLIPS = {}

EASE = {
    "linear": lambda u: u,
    "smooth": lambda u: u * u * (3 - 2 * u),
    "in": lambda u: u * u,
    "out": lambda u: 1 - (1 - u) * (1 - u),
    "inout": lambda u: 4 * u * u * u if u < 0.5 else 1 - ((-2 * u + 2) ** 3) / 2,
    "hold": lambda u: 0.0 if u < 1 else 1.0,
    "back": lambda u: 1 + 2.2 * (u - 1) ** 3 + 1.2 * (u - 1) ** 2,
}


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def smooth(e0, e1, x):
    if e0 == e1:
        return 1.0 if x >= e1 else 0.0
    t = clamp((x - e0) / (e1 - e0))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def kf(points, t):
    """Piecewise smooth interpolation through [(time, value), ...]."""
    if t <= points[0][0]:
        return points[0][1]
    for (t0, v0), (t1, v1) in zip(points, points[1:]):
        if t0 <= t <= t1:
            return lerp(v0, v1, smooth(t0, t1, t))
    return points[-1][1]


def bell(t, t0, t1):
    """0 -> 1 -> 0 smooth bump over [t0, t1]."""
    if t <= t0 or t >= t1:
        return 0.0
    return math.sin(math.pi * (t - t0) / (t1 - t0)) ** 2


def pulse(t, t0, t1, rise=0.25, fall=0.25):
    """Smooth 0 -> 1 -> 0 with separate rise/fall fractions."""
    if t <= t0 or t >= t1:
        return 0.0
    u = (t - t0) / (t1 - t0)
    if u < rise:
        return smooth(0.0, rise, u)
    if u > 1.0 - fall:
        return smooth(1.0, 1.0 - fall, u)
    return 1.0


class Clip:
    def __init__(self, cid, dur, form="one_shot", layer="full_body", root_motion="in_place", base=None,
                 notes="", speed=0.0, direction=(0.0, -1.0), entry="", exit="", blend_in=0.15, blend_out=0.2,
                 additive_base=None, state=""):
        assert cid not in CLIPS, cid
        self.id = cid
        self.dur = float(dur)
        self.form = form
        self.loop = form == "loop"
        self.layer = layer
        self.root_motion = root_motion
        self.base = base if base is not None else Pose()
        self.notes = notes
        self.speed = speed
        self.direction = direction
        self.entry = entry or state or "any"
        self.exit = exit or state or "any"
        self.blend_in = blend_in
        self.blend_out = blend_out
        self.additive_base = additive_base
        self.keys = []
        self.events = []
        self.fn = None
        CLIPS[cid] = self

    @property
    def frames(self):
        return int(round(self.dur * FPS))

    def key(self, t, pose=None, ease="smooth", **kw):
        prev = self.keys[-1][1] if self.keys else self.base
        p = (prev if pose is None else pose).copy()
        if kw:
            p.set(**kw)
        self.keys.append((float(t), normalize_pose(p), ease))
        return self

    def at_key(self, t, ease="smooth", **kw):
        """Key the pose the clip already has at time t (after layers) with tweaks."""
        p = self.at(t)
        if kw:
            p.set(**kw)
        self.keys.append((float(t), normalize_pose(p), ease))
        return self

    def event(self, name, t, **data):
        self.events.append(dict(name=name, t=round(float(t), 4), data=data))
        return self

    def add_layer(self, fn):
        """Procedural layer applied after key interpolation: fn(t, pose)."""
        self.fn = fn
        return self

    def at(self, t):
        ks = self.keys
        if not ks:
            p = self.base.copy()
        elif t <= ks[0][0]:
            p = ks[0][1].copy()
        elif t >= ks[-1][0]:
            p = ks[-1][1].copy()
        else:
            p = ks[-1][1].copy()
            for (t0, p0, _), (t1, p1, e1) in zip(ks, ks[1:]):
                if t0 <= t <= t1:
                    u = (t - t0) / max(t1 - t0, 1e-9)
                    p = blend(p0, p1, EASE[e1](u))
                    break
        if self.fn:
            self.fn(t, p)
        return p

    def frame_pose(self, f):
        return self.at(f / FPS)

    def finish(self):
        if self.loop and self.keys and self.keys[-1][0] < self.dur - 1e-6:
            self.keys.append((self.dur, self.keys[0][1].copy(), "linear"))
        return self


def load_all():
    """Import every clips_*.py module next to this file (they register on import)."""
    import glob
    import importlib
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    for f in sorted(glob.glob(os.path.join(here, "clips_*.py"))):
        importlib.import_module(os.path.splitext(os.path.basename(f))[0])
    return CLIPS
