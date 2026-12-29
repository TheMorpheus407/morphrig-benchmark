"""Walk, run and sprint cycles for eight directions.

Stance feet move on the reverse-foot controls exactly opposite to the travel velocity, so the heel, ball
and toe pivots stay world-stationary when the host moves the character at the nominal speed."""
import math
from mathutils import Vector

from mg_params import FPS
from anim_core import rot, merge
from anim_poses import RELAXED, hand, ANKLE
from anim_clip import Clip, sstep, lerp, pelvis_fit

# travel direction (degrees from forward, + = left) and hip turn (degrees) per suffix
DIRS = {
    "f": (0, 0), "fl": (45, 25), "l": (90, 45), "bl": (135, -35), "b": (180, 0), "br": (-135, 35),
    "r": (-90, -45), "fr": (-45, -25),
}

WALK = dict(speed=1.50, T=28, beta=0.60, lift=0.070, drop=0.030, bob=0.018, sway=0.022, yaw=7, roll=4,
            lean=4, arm=22, elbow=(16, 34), width=0.090, tang=0.45, center=0.0, curl=0.30, focus=0.25)
RUN = dict(speed=4.00, T=20, beta=0.33, lift=0.200, drop=0.060, bob=0.038, sway=0.012, yaw=10, roll=5,
           lean=11, arm=38, elbow=(72, 96), width=0.078, tang=0.26, center=-0.090, curl=0.65, focus=0.55)
SPRINT = dict(speed=6.50, T=17, beta=0.25, lift=0.330, drop=0.080, bob=0.040, sway=0.008, yaw=13, roll=5,
              lean=22, arm=58, elbow=(88, 104), width=0.070, tang=0.22, center=-0.160, curl=0.55, focus=0.9)


def direction_tuning(gait, key):
    g = dict(gait)
    ang, hips = DIRS[key]
    lateral = abs(math.sin(math.radians(ang)))
    back = max(0.0, -math.cos(math.radians(ang)))
    run = g["speed"] > 2.0
    if key in ("l", "r"):
        g["T"] = 18 if run else 22
        g["beta"] = 0.29 if run else 0.55
    elif key in ("fl", "fr"):
        g["T"] = 19 if run else 26
    elif key in ("bl", "br"):
        g["T"] = 18 if run else 24
        g["beta"] = 0.30 if run else 0.58
    elif key == "b":
        g["T"] = 19 if run else 26
        g["beta"] = 0.31 if run else 0.58
    g["lean"] = g["lean"] * (1.0 - 0.75 * back) * (1.0 - 0.35 * lateral)
    g["arm"] = g["arm"] * (1.0 - 0.45 * lateral - 0.40 * back)
    g["center"] = g["center"] * (1.0 - back) - 0.3 * g["center"] * back
    g["lift"] = g["lift"] * (1.0 - 0.45 * back - 0.25 * lateral)
    if run:
        g["drop"] += 0.015 * lateral
    else:
        g["drop"] += 0.012 * lateral
    return g, ang, hips


def foot_roll_profile(rel_angle, run):
    """(contact roll, heel-off start, lift roll) for the direction of travel relative to the foot."""
    a = abs(rel_angle)
    if a < 70:
        return (-6.0 if run else -17.0), (0.45 if run else 0.58), (48.0 if run else 36.0)
    if a > 115:
        return 26.0, 0.70, -11.0
    return 7.0, 0.55, 20.0


class Gait:
    def __init__(self, params, key):
        g, ang, hips = direction_tuning(params, key)
        self.g, self.ang, self.hips = g, ang, hips
        a = math.radians(ang)
        self.dir = Vector((math.sin(a), -math.cos(a), 0))
        self.T = g["T"]
        self.run = g["speed"] > 2.0
        self.E = g["speed"] * g["beta"] * self.T / FPS          # stance travel
        R = rot(0, hips, 0)
        self.neutral = {}
        for side, sx in (("l", 1), ("r", -1)):
            self.neutral[side] = R @ Vector((sx * g["width"], 0.012, ANKLE))
        # keep the two foot tracks apart across the travel direction
        perp = Vector((-self.dir.y, self.dir.x, 0))
        if perp.dot(self.neutral["l"] - self.neutral["r"]) < 0:
            perp = -perp
        sep = (self.neutral["l"] - self.neutral["r"]).dot(perp)
        want = 0.20 if abs(math.sin(a)) > 0.9 else 0.17 if abs(math.sin(a)) > 0.5 else 0.15
        if sep < want:
            self.neutral["l"] += perp * (want - sep) / 2
            self.neutral["r"] -= perp * (want - sep) / 2

    def foot(self, side, phase):
        g = self.g
        sx = 1 if side == "l" else -1
        ph = (phase - (0.0 if side == "l" else 0.5)) % 1.0
        beta = g["beta"]
        yaw = self.hips * 0.85 + sx * 6.0
        rel = self.ang - yaw
        rel = (rel + 180) % 360 - 180
        r0, off_start, r1 = foot_roll_profile(rel, self.run)
        n = self.neutral[side] + self.dir * g["center"]
        ahead = n + self.dir * (self.E * 0.5)
        behind = n - self.dir * (self.E * 0.5)
        pitch = 0.0
        if ph <= beta:
            u = ph / beta
            pos = ahead.lerp(behind, u)
            roll = r0 * (1 - sstep(0.0, 0.22, u)) + r1 * sstep(off_start, 1.0, u)
            planted = True
        else:
            w = (ph - beta) / (1 - beta)
            m = -self.dir * (g["speed"] * (1 - beta) * self.T / FPS) * g["tang"]
            w2, w3 = w * w, w * w * w
            pos = behind * (2 * w3 - 3 * w2 + 1) + m * (w3 - 2 * w2 + w) + ahead * (-2 * w3 + 3 * w2) + \
                m * (w3 - w2)
            lift = math.sin(math.pi * min(1.0, w ** (0.75 if self.run else 0.9)))
            pos.z = ANKLE + g["lift"] * lift ** 1.2
            roll = r1 * (1 - sstep(0.0, 0.34, w)) + r0 * sstep(0.68, 1.0, w)
            if abs(rel) < 70:
                pitch = (34 if self.run else 14) * math.sin(math.pi * min(1.0, w / 0.62)) - \
                    (6 if self.run else 9) * math.sin(math.pi * max(0.0, (w - 0.62) / 0.38))
            elif abs(rel) > 115:
                pitch = -6 * math.sin(math.pi * w) + (18 if self.run else 10) * math.sin(math.pi * min(1.0, w / 0.5))
            planted = False
        knee = rot(0, yaw * 0.65 + self.hips * 0.25, 0) @ Vector((sx * 0.07, -1.0, 0.0))
        return dict(pos=(pos.x, pos.y, pos.z), yaw=yaw, pitch=pitch, roll=roll, knee=tuple(knee)), planted

    def pose(self, phase):
        g = self.g
        a = math.radians(self.ang)
        fwd, side_ = math.cos(a), math.sin(a)
        if self.run:
            bob = -g["bob"] * math.cos(4 * math.pi * (phase - g["beta"] / 2))
        else:
            bob = g["bob"] * math.cos(4 * math.pi * (phase - 0.30))
        swy = g["sway"] * math.cos(2 * math.pi * (phase - 0.28))
        sway = rot(0, self.hips, 0) @ Vector((swy, 0, 0))
        twist = -g["yaw"] * math.cos(2 * math.pi * phase) * (fwd if abs(fwd) > 0.3 else 0.3)
        roll_h = -g["roll"] * math.cos(2 * math.pi * (phase - 0.28))
        pelvis = (sway.x + 0.02 * side_, sway.y - 0.012 * fwd * g["lean"] / 10, -g["drop"] + bob)
        pitch = g["lean"] * 0.55 * max(fwd, -0.35)
        roll_lean = g["lean"] * 0.45 * side_
        pose = dict(
            pelvis=pelvis, pelvis_rot=(pitch, self.hips + twist, roll_lean + roll_h),
            spine=(g["lean"] * 0.40 * max(fwd, -0.2), -self.hips * 0.55 - twist * 0.75, -roll_h * 0.7 + roll_lean * 0.2),
            chest=(g["lean"] * 0.10, -self.hips * 0.42 - twist * 0.65, -roll_h * 0.2),
            neck=(-g["lean"] * 0.30, -self.hips * 0.02, 0),
            head=(-g["lean"] * 0.55 + 1.5 * math.cos(4 * math.pi * phase), twist * 0.25, -roll_lean * 0.5),
        )
        swing = g["arm"] * math.cos(2 * math.pi * phase)
        for s, sx, sgn in (("l", 1, -1.0), ("r", -1, 1.0)):
            alpha = sgn * swing + (9 if self.run else 2)
            e0, e1 = g["elbow"]
            elbow = e0 + (e1 - e0) * max(0.0, min(1.0, 0.5 + alpha / (2 * max(g["arm"], 1))))
            if s == "r":
                alpha *= 0.85          # the cybernetic arm carries the emitter a little stiller
            out = (0.21 if self.run else 0.17) + 0.14 * abs(side_)
            upper = rot(-alpha, 0, 0) @ Vector((sx * out, 0.02, -1.0))
            lower = rot(-(alpha + elbow), 0, 0) @ Vector((sx * out * (0.40 + 0.45 * abs(side_)), 0.02, -1.0))
            pose["arm_" + s] = dict(upper=tuple(upper), lower=tuple(lower), palm=(-sx, 0.1, 0.0), space="chest")
        curl = g["curl"]
        pose["fingers_l"] = dict(curl=curl, thumb=-0.1)
        pose["fingers_r"] = dict(curl=curl, thumb=-0.1)
        planted = {}
        for s in ("l", "r"):
            pose["foot_" + s], planted[s] = self.foot(s, phase)
        face = {"exp_focus": g["focus"]}
        if g["speed"] > 5:
            face["jawOpen"] = 0.16 + 0.06 * math.cos(4 * math.pi * phase)
            face["mouthWide"] = 0.25
        elif self.run:
            face["jawOpen"] = 0.07 + 0.04 * math.cos(4 * math.pi * phase)
        pose["face"] = face
        return pose, planted


def build_cycle(cid, params, key):
    gait = Gait(params, key)
    T = gait.T
    clip = Clip(cid, T, form="loop", layer="locomotion", entry="locomotion", exit="locomotion")
    clip.speed = gait.g["speed"] * 100
    clip.direction = gait.ang
    clip.decimate = True
    v = gait.dir * gait.g["speed"]
    clip.travel = lambda f: (v.x * f / FPS, v.y * f / FPS, 0.0)
    clip.air_drag = (v.x, v.y)
    poses, plants = [], []
    for f in range(T + 1):
        p, pl = gait.pose((f % T) / T)
        poses.append(p)
        plants.append(pl)
    # lower the pelvis where the legs would over-extend, smoothed over time
    need = [pelvis_fit(p) for p in poses[:T]]
    for _ in range(2):
        need = [max(need[i], 0.5 * (need[i - 1] + need[(i + 1) % T])) for i in range(T)]
    need = [(need[i - 1] + 2 * need[i] + need[(i + 1) % T]) / 4 if need[i] < max(need[i - 1], need[(i + 1) % T])
            else need[i] for i in range(T)]
    for f in range(T + 1):
        px, py, pz = poses[f]["pelvis"]
        poses[f]["pelvis"] = (px, py, pz - need[f % T])
        clip.key(f, poses[f], "linear")
    for s in ("l", "r"):
        f = 0
        run = []
        for f in range(T):
            if plants[f][s]:
                run.append(f)
        if run:
            # split wrapped intervals
            start = run[0]
            prev = run[0]
            for f in run[1:] + [None]:
                if f is None or f != prev + 1:
                    clip.planted(s, start, prev)
                    start = f
                prev = f
    clip.event(0, "foot_l")
    clip.event(round(T / 2), "foot_r")
    clip.notes = "nominal %d cm/s, direction %+d deg, hips %+d deg" % (clip.speed, gait.ang, gait.hips)
    return clip


def build():
    out = []
    for key in DIRS:
        out.append(build_cycle("walk_" + key, WALK, key))
    for key in DIRS:
        out.append(build_cycle("run_" + key, RUN, key))
    out.append(build_cycle("sprint_f", SPRINT, "f"))
    return out
