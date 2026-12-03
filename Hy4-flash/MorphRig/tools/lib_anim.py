"""Procedural authoring of the complete named animation inventory.

All poses are authored here as editable key pose data. `build_blend.py` writes the
result to Blender actions on the export skeleton. Re-running the generator after
editing a pose function rebakes every action (see docs/rig_usage.md).
"""
import math

FINGERS = ["thumb", "index", "middle", "ring", "pinky"]
SIDES = ("L", "R")


class Pose:
    def __init__(self):
        self.r = {}        # bone -> (x, y, z) degrees
        self.t = {}        # bone -> (x, y, z) metres
        self.s = {}        # shape key -> 0..1

    def copy(self):
        p = Pose()
        p.r = dict(self.r); p.t = dict(self.t); p.s = dict(self.s)
        return p

    def rot(self, bone, x=0.0, y=0.0, z=0.0):
        self.r[bone] = (x, y, z)
        return self

    def add_rot(self, bone, x=0.0, y=0.0, z=0.0):
        old = self.r.get(bone, (0, 0, 0))
        self.r[bone] = (old[0] + x, old[1] + y, old[2] + z)
        return self

    def loc(self, bone, x=0.0, y=0.0, z=0.0):
        self.t[bone] = (x, y, z)
        return self

    def shape(self, name, v=1.0):
        self.s[name] = max(0.0, min(1.0, v))
        return self


def blend(a, b, u, ease=None):
    if ease == "smooth":
        u = u * u * (3 - 2 * u)
    elif ease == "in":
        u = u * u
    elif ease == "out":
        u = 1 - (1 - u) ** 2
    out = Pose()
    for k in set(a.r) | set(b.r):
        va = a.r.get(k, (0, 0, 0)); vb = b.r.get(k, (0, 0, 0))
        out.r[k] = tuple(va[i] + (vb[i] - va[i]) * u for i in range(3))
    for k in set(a.t) | set(b.t):
        va = a.t.get(k, (0, 0, 0)); vb = b.t.get(k, (0, 0, 0))
        out.t[k] = tuple(va[i] + (vb[i] - va[i]) * u for i in range(3))
    for k in set(a.s) | set(b.s):
        va = a.s.get(k, 0.0); vb = b.s.get(k, 0.0)
        out.s[k] = va + (vb - va) * u
    return out


def add_pose(a, b, w=1.0):
    out = a.copy()
    for k, v in b.r.items():
        o = out.r.get(k, (0, 0, 0))
        out.r[k] = tuple(o[i] + w * v[i] for i in range(3))
    for k, v in b.t.items():
        o = out.t.get(k, (0, 0, 0))
        out.t[k] = tuple(o[i] + w * v[i] for i in range(3))
    for k, v in b.s.items():
        out.s[k] = max(0.0, min(1.0, out.s.get(k, 0) + w * v))
    return out


def seq(keys, ease="smooth"):
    """keys: [(t_seconds, Pose), ...] -> callable f(t)."""
    keys = sorted(keys, key=lambda k: k[0])
    def f(t):
        if t <= keys[0][0]:
            return keys[0][1].copy()
        for (t0, p0), (t1, p1) in zip(keys[:-1], keys[1:]):
            if t <= t1:
                return blend(p0, p1, (t - t0) / max(1e-6, t1 - t0), ease)
        return keys[-1][1].copy()
    return f


def curve(keys, ease="smooth"):
    """Interpolate scalar key points [(t, value), ...]."""
    keys = sorted(keys, key=lambda k: k[0])
    def f(t):
        if t <= keys[0][0]:
            return keys[0][1]
        for (t0, v0), (t1, v1) in zip(keys[:-1], keys[1:]):
            if t <= t1:
                u = (t - t0) / max(1e-6, t1 - t0)
                if ease == "smooth":
                    u = u * u * (3 - 2 * u)
                return v0 + (v1 - v0) * u
        return keys[-1][1]
    return f


def cycle(keys, period, ease="smooth"):
    """Wrap a seq into a loop; keys should span 0..period."""
    base = seq(keys, ease)
    def f(t):
        return base(t % period)
    return f


# ---------------------------------------------------------------------------
# Anatomy helpers. Bone-local Euler axes were calibrated against rest bones:
# down-pointing limb: -X = forward swing, -sign*Z = lateral lift, Y = twist.
# up-pointing spine: +X = lean forward, +Y = turn left, +Z = lean right.
# ---------------------------------------------------------------------------

def arm(p, s, swing=0.0, lift=0.0, elbow=0.0, wrist=0.0, twist=0.0,
        fingers=0.0, spread=0.0, thumb=0.0):
    sg = 1 if s == "L" else -1
    p.rot("upperarm_" + s, -swing, twist, -sg * lift)
    p.rot("forearm_" + s, -elbow, 0, 0)
    p.rot("hand_" + s, -wrist, 0, 0)
    for f in FINGERS:
        n = 2 if f == "thumb" else 3
        base = {"thumb": -14, "index": 0, "middle": 0, "ring": 4, "pinky": 8}[f]
        for k in range(1, n + 1):
            nm = "%s_%02d_%s" % (f, k, s)
            c = fingers * (1.0 if k == 1 else 0.85 if k == 2 else 0.7)
            if f == "thumb":
                p.rot(nm, -thumb * 30, 0, sg * (12 + c * 35))
            else:
                p.rot(nm, -c * 55, 0, sg * spread * (f in ("index", "pinky")) * 12 + base * 0.15)
    return p


def leg(p, s, swing=0.0, sideways=0.0, knee=0.0, ankle=0.0, toe=0.0, twist=0.0):
    sg = 1 if s == "L" else -1
    p.rot("thigh_" + s, -swing, twist, -sg * sideways)
    p.rot("shin_" + s, knee, 0, 0)
    p.rot("foot_" + s, ankle, 0, 0)
    p.rot("toe_" + s, toe, 0, 0)
    return p


def torso(p, lean=0.0, twist=0.0, side=0.0, crouch=0.0):
    p.rot("pelvis", lean * 0.18, twist * 0.15, side * 0.2)
    p.rot("spine_01", lean * 0.30, twist * 0.25, side * 0.3)
    p.rot("spine_02", lean * 0.32, twist * 0.35, side * 0.3)
    p.rot("chest", lean * 0.20, twist * 0.25, side * 0.2)
    if crouch:
        p.loc("pelvis", 0, 0, -crouch)
    return p


def head(p, yaw=0.0, pitch=0.0, roll=0.0, neck=0.4):
    p.rot("neck", pitch * neck * 0.5, yaw * neck * 0.5, roll * neck * 0.5)
    p.rot("head", pitch * (1 - neck * 0.5), yaw * (1 - neck * 0.5), roll * (1 - neck * 0.5))
    return p


def eyes(p, yaw=0.0, pitch=0.0):
    for s in SIDES:
        p.rot("eye_" + s, pitch, yaw, 0)
    return p


def face(p, **kw):
    for k, v in kw.items():
        if k in ("blink_L", "blink_R", "squint_L", "squint_R", "brow_up_L",
                 "brow_up_R", "brow_down_L", "brow_down_R", "cheek_L", "cheek_R",
                 "jaw_open", "lip_closure", "smile", "frown", "wide", "pucker",
                 "funnel", "tongue_out", "vis_MBP", "vis_FV", "vis_open",
                 "vis_wide", "vis_round", "vis_tongue_teeth", "vis_consonant",
                 "blade_extend"):
            p.shape(k, v)
    return p


def neutral():
    p = Pose()
    torso(p, lean=2, crouch=0.01)
    for s in SIDES:
        arm(p, s, swing=4, lift=10, elbow=9, fingers=0.08)
        leg(p, s, knee=6, ankle=-4)
    head(p, pitch=-1)
    face(p, lip_closure=0.35)
    return p


def combat():
    p = neutral()
    torso(p, lean=6, crouch=0.05)
    for s in SIDES:
        arm(p, s, swing=22, lift=20, elbow=48, fingers=0.45)
        leg(p, s, swing=0, sideways=4, knee=16, ankle=-8)
    head(p, yaw=0, pitch=2)
    face(p, brow_down_L=0.35, brow_down_R=0.35, lip_closure=0.55)
    return p


def wounded():
    p = neutral()
    torso(p, lean=11, twist=-6, side=5, crouch=0.07)
    arm(p, "L", swing=2, lift=4, elbow=18, fingers=0.15)
    arm(p, "R", swing=25, lift=4, elbow=70, fingers=0.5)
    leg(p, "L", knee=20, ankle=-8)
    leg(p, "R", swing=-8, knee=22, ankle=-10)
    head(p, yaw=8, pitch=9, roll=-5)
    face(p, brow_up_L=0.4, brow_down_R=0.3, frown=0.5, squint_L=0.4)
    return p


def look_dir(p, yaw, pitch):
    head(p, yaw=yaw * 0.6, pitch=pitch * 0.7)
    eyes(p, yaw=yaw * 0.5, pitch=pitch * 0.5)
    return p


def gait(t, speed, direction_deg, phase=0.0):
    """Directional gait: stride vector expressed in body-local space."""
    p = neutral()
    a = math.radians(direction_deg)
    fwd, side = math.cos(a), math.sin(a)
    rate = {"walk": 2 * math.pi / 1.0, "run": 2 * math.pi / 0.72,
            "sprint": 2 * math.pi / 0.52}[speed]
    amp = {"walk": 26, "run": 42, "sprint": 52}[speed]
    knee_amp = {"walk": 30, "run": 55, "sprint": 68}[speed]
    w = t * rate + phase
    for s in SIDES:
        sg = 1 if s == "L" else -1
        ph = w + (0 if sg > 0 else math.pi)
        swing = amp * fwd * math.sin(ph)
        side_step = amp * 0.55 * side * math.sin(ph)
        knee = max(0, knee_amp * (0.5 - 0.5 * math.cos(ph)))
        lift = abs(side_step) * 0.35
        leg(p, s, swing=swing, sideways=side_step * 0.55 + lift * 0.2,
            knee=knee, ankle=-knee * 0.25 + 4 * math.sin(ph))
        arm(p, s, swing=-swing * 0.72, lift=8, elbow=28 + max(0, swing) * 0.3,
            fingers=0.25)
    bob = 0.018 * math.cos(2 * w) * (1 if speed == "walk" else 2)
    p.loc("pelvis", 0, 0, -abs(bob))
    torso(p, lean={"walk": 2, "run": 9, "sprint": 18}[speed] + abs(fwd) * 2,
          side=-side * 4, twist=-side * 5 * math.sin(w))
    return p


def aim_pose(pitch_idx, yaw_idx):
    p = combat()
    pitch = (-35, 0, 35)[pitch_idx]
    yaw = (-60, 0, 60)[yaw_idx]
    look_dir(p, yaw, pitch)
    torso(p, lean=4 + pitch * 0.04, twist=yaw * 0.25)
    # stable two-handed weapon presentation
    arm(p, "L", swing=42 + pitch * 0.25, lift=14 + yaw * 0.06,
        elbow=62, wrist=-pitch * 0.25, fingers=0.75)
    arm(p, "R", swing=36 + pitch * 0.25, lift=6 - yaw * 0.05,
        elbow=72, wrist=-pitch * 0.2, fingers=0.6)
    leg(p, "L", swing=10, sideways=5, knee=18)
    leg(p, "R", swing=-10, sideways=5, knee=18)
    face(p, squint_L=0.35, squint_R=0.35, lip_closure=0.7)
    return p


def hit_pose(direction):
    p = Pose()
    k = {"F": (-1, 0), "B": (1, 0), "L": (0, -1), "R": (0, 1)}[direction]
    torso(p, lean=12 * k[0] + 4, twist=14 * k[1], side=10 * k[1])
    head(p, yaw=-12 * k[1], pitch=-8 * k[0])
    arm(p, "L", swing=18 * k[0], lift=12, elbow=30)
    arm(p, "R", swing=18 * k[0], lift=12, elbow=30)
    face(p, brow_up_L=0.6, brow_up_R=0.6, jaw_open=0.4)
    return p


def death_pose(front):
    p = Pose()
    if front:
        p.loc("pelvis", 0, -0.04, -0.82)
        torso(p, lean=62)
        p.rot("pelvis", 60, 0, 0)
        head(p, pitch=-28)
        for s in SIDES:
            arm(p, s, swing=95, lift=34, elbow=24, fingers=0.2)
            leg(p, s, swing=-28, sideways=12, knee=48, ankle=16)
    else:
        p.loc("pelvis", 0, 0.08, -0.84)
        torso(p, lean=-58)
        p.rot("pelvis", -58, 0, 0)
        head(p, pitch=32)
        for s in SIDES:
            arm(p, s, swing=-68, lift=46, elbow=38, fingers=0.2)
            leg(p, s, swing=24, sideways=10, knee=36, ankle=-12)
    face(p, jaw_open=0.25, blink_L=0.3, blink_R=0.3)
    return p


def prone_pose(front):
    p = death_pose(front)
    p.s["jaw_open"] = 0.1
    return p


def kneel_pose():
    p = Pose()
    p.loc("pelvis", 0, 0, -0.34)
    torso(p, lean=8)
    leg(p, "L", swing=-42, knee=96, ankle=18)
    leg(p, "R", swing=24, knee=88, ankle=-16)
    arm(p, "L", swing=38, lift=16, elbow=32)
    arm(p, "R", swing=20, lift=20, elbow=42)
    return p


def overhead_reach():
    p = Pose()
    torso(p, lean=-4, twist=0)
    arm(p, "L", swing=8, lift=156, elbow=14, fingers=0.35)
    arm(p, "R", swing=6, lift=148, elbow=22, fingers=0.3)
    leg(p, "L", knee=12); leg(p, "R", knee=12)
    return p


# ---------------------------------------------------------------------------
# Full 96-entry inventory. Each entry returns (fn, metadata).
# ---------------------------------------------------------------------------

def build_inventory(dialogue_frames=0, dialogue_visemes=None):
    inv = {}
    def put(name, fn, dur, loop=False, root=False, layer="fullbody", events=None,
            additive=False, speed=0.0, note=""):
        inv[name] = dict(fn=fn, duration=dur, loop=loop, root_motion=root,
                         layer=layer, events=events or [], additive=additive,
                         nominal_speed=speed, note=note)

    # --- idles -------------------------------------------------------------
    def idle(t, base, amp, shift):
        p = base.copy()
        br = math.sin(2 * math.pi * t / 3.0)
        p.loc("pelvis", math.sin(2 * math.pi * t / 4.2) * amp * 0.01, 0, br * amp * 0.012)
        torso(p, lean=base.r["spine_01"][0] + br * 2 * amp,
              twist=math.sin(2 * math.pi * t / 5.0) * 4 * shift)
        head(p, yaw=math.sin(2 * math.pi * t / 5.0 + 0.8) * 7 * shift,
             pitch=br * 1.5)
        blink = max(0.0, 1 - abs((t % 3.4) - 0.10) / 0.07)
        face(p, blink_L=blink, blink_R=blink)
        return p
    put("idle_relaxed", lambda t: idle(t, neutral(), 1.0, 1.0), 4.0, True)
    put("idle_combat", lambda t: idle(t, combat(), 0.7, 0.6), 3.5, True)
    put("idle_wounded", lambda t: idle(t, wounded(), 0.55, 0.4), 4.0, True)

    # --- locomotion --------------------------------------------------------
    dirs = [("f", 0), ("fl", 45), ("l", 90), ("bl", 135),
            ("b", 180), ("br", 225), ("r", 270), ("fr", 315)]
    for mode, dur, spd in (("walk", 1.0, 1.5), ("run", 0.72, 4.0)):
        for nm, ang in dirs:
            speed_nom = spd
            put("%s_%s" % (mode, nm),
                lambda t, a=ang, m=mode: gait(t, m, a), dur, True,
                speed=speed_nom,
                events=[("foot_L", 0.0), ("foot_R", dur / 2),
                        ("foot_L", dur)], note="body-relative %s gait" % nm)
    put("sprint_f", lambda t: gait(t, "sprint", 0), 0.56, True, speed=6.5,
        events=[("foot_L", 0.0), ("foot_R", 0.28)])

    # --- starts / stops / turns -------------------------------------------
    put("start_f", seq([(0, neutral()), (0.16, gait(0.12, "run", 0)),
                        (0.44, gait(0.4, "run", 0))]), 0.5,
        events=[("contact", 0.10)])
    put("stop_f", seq([(0, gait(0.1, "run", 0)), (0.24, gait(0.3, "walk", 0)),
                       (0.52, combat())]), 0.55, events=[("plant", 0.42)])
    for nm, ang in (("turn_l90", 90), ("turn_r90", -90),
                    ("pivot_l180", 180), ("pivot_r180", -180)):
        def turn_fn(t, a=ang):
            u = max(0.0, min(1.0, t / 0.6))
            p = combat().copy()
            p.loc("root", 0, 0, 0)
            p.r["root"] = (0, math.radians(a) * (u * u * (3 - 2 * u)), 0)
            p = add_pose(p, gait(t, "walk", 0 if abs(a) <= 90 else 180), 0.45)
            leg(p, "L", swing=18 * math.sin(math.pi * u) * (1 if a > 0 else -1), knee=14)
            leg(p, "R", swing=-18 * math.sin(math.pi * u) * (1 if a > 0 else -1), knee=14)
            return p
        put(nm, turn_fn, 0.6, events=[("step", 0.24), ("settle", 0.55)])

    # --- jumps / falls -----------------------------------------------------
    put("jump_start", seq([(0, neutral()), (0.16, Pose().loc("pelvis", 0, 0, -0.14)),
                           (0.34, overhead_reach())]), 0.38, events=[("takeoff", 0.34)])
    def air_fn(t):
        p = Pose(); p.loc("pelvis", 0, 0, 0.06)
        arm(p, "L", swing=110, lift=32, elbow=24)
        arm(p, "R", swing=105, lift=28, elbow=30)
        leg(p, "L", swing=-24, sideways=8, knee=52)
        leg(p, "R", swing=16, sideways=8, knee=38)
        face(p, jaw_open=0.4)
        return p
    put("jump_air", lambda t: air_fn(t), 0.6, True)
    put("jump_land", seq([(0, air_fn(0)), (0.14, kneel_pose()),
                          (0.42, neutral())]), 0.5, events=[("land", 0.14)])
    def fall_fn(t):
        p = Pose()
        arm(p, "L", swing=128, lift=44, elbow=20, fingers=0.8)
        arm(p, "R", swing=118, lift=40, elbow=26, fingers=0.8)
        leg(p, "L", swing=-12, sideways=14, knee=36)
        leg(p, "R", swing=20, sideways=14, knee=28)
        torso(p, lean=10)
        face(p, jaw_open=0.5, brow_up_L=0.6, brow_up_R=0.6)
        return p
    put("fall", lambda t: fall_fn(t), 0.8, True)
    put("land_heavy", seq([(0, fall_fn(0)), (0.12, kneel_pose()),
                           (0.30, kneel_pose()), (0.72, combat())]), 0.8,
        events=[("impact", 0.12), ("recover", 0.55)])

    # --- root-motion dashes ------------------------------------------------
    for nm, ang in (("dash_f", 0), ("dash_b", 180), ("dash_l", 90), ("dash_r", -90)):
        a = math.radians(ang)
        def dash_fn(t, a=a):
            u = max(0.0, min(1.0, t / 0.42))
            e = u * u * (3 - 2 * u)
            p = combat().copy()
            p.loc("root", 2.0 * e * math.sin(a), -2.0 * e * math.cos(a), 0)
            p = add_pose(p, Pose(), 0)
            torso(p, lean=22)
            arm(p, "L", swing=68, lift=20, elbow=36)
            arm(p, "R", swing=-44, lift=16, elbow=48)
            leg(p, "L", swing=36, knee=28)
            leg(p, "R", swing=-32, knee=24)
            return p
        put(nm, dash_fn, 0.42, root=True, speed=2.0 / 0.42,
            events=[("dash_start", 0.0), ("dash_end", 0.42)])

    # --- blink -------------------------------------------------------------
    put("blink_out", seq([(0, combat()), (0.12, Pose().shape("blade_extend", 0).copy()),
                          (0.30, Pose().loc("pelvis", 0, 0, -0.05))]), 0.34,
        events=[("teleport_event", 0.30)])
    put("blink_in", seq([(0, Pose().loc("pelvis", 0, 0, -0.05)),
                         (0.14, combat()), (0.34, combat())]), 0.36,
        events=[("land", 0.14)])

    # --- melee -------------------------------------------------------------
    def melee(t, kind):
        u = t / 0.8
        p = combat().copy()
        if kind == 1:
            keys = [(0, 0), (0.22, -40), (0.46, 118), (0.62, 96), (1.0, 18)]
        elif kind == 2:
            keys = [(0, 18), (0.26, 108), (0.50, -52), (0.68, -38), (1.0, 14)]
        else:
            keys = [(0, 12), (0.30, -86), (0.58, 148), (0.74, 120), (1.0, 24)]
        sw = curve(keys)(u)
        arm(p, "R", swing=sw, lift=22, elbow=30 + abs(sw) * 0.16, fingers=0.85)
        arm(p, "L", swing=-30 + sw * 0.18, lift=12, elbow=48, fingers=0.5)
        torso(p, lean=8 + sw * 0.06, twist=sw * 0.22)
        leg(p, "R", swing=-14, knee=18); leg(p, "L", swing=12, knee=16)
        face(p, blade_extend=1.0, brow_down_L=0.5, brow_down_R=0.5)
        return p
    for i in (1, 2, 3):
        put("melee_%d" % i, lambda t, k=i: melee(t, k), 0.8,
            events=[("hit_window", 0.34 if i != 2 else 0.40),
                    ("recovery", 0.62)], note="forearm blade slash")

    # --- ranged ------------------------------------------------------------
    def ranged(t, burst=False):
        p = aim_pose(1, 1).copy()
        if burst:
            u = t / 0.62
            rec = max(0, 1 - abs((u * 3) % 1 - 0.08) / 0.22)
        else:
            u = t / 0.30
            rec = max(0, 1 - abs(u - 0.35) / 0.3)
        arm(p, "L", swing=46 + rec * 12, lift=14, elbow=64 + rec * 10, fingers=0.85)
        face(p, squint_L=0.5, squint_R=0.5, lip_closure=0.7)
        return p
    put("ranged_fire", ranged, 0.30, layer="upperbody", events=[("muzzle", 0.11)])
    put("ranged_burst", lambda t: ranged(t, True), 0.62, layer="upperbody",
        events=[("muzzle", 0.07), ("muzzle", 0.27), ("muzzle", 0.47)])

    # --- reload ------------------------------------------------------------
    def reload_fn(t):
        p = combat().copy()
        u = t / 1.7
        if u < 0.28:
            k = u / 0.28
            arm(p, "R", swing=20 + 42 * k, lift=14, elbow=46 + 40 * k, fingers=0.2 + k * 0.6)
            p.loc("cell", 0.05 * k, -0.04 * k, 0.02 * k)
        elif u < 0.58:
            k = (u - 0.28) / 0.30
            arm(p, "R", swing=62 - 20 * k, lift=12, elbow=86 - 26 * k, fingers=0.85)
            p.loc("cell", 0.05 - 0.10 * k, -0.04 - 0.06 * k, 0.02 + 0.10 * k)
        elif u < 0.78:
            k = (u - 0.58) / 0.20
            arm(p, "L", swing=42, lift=14, elbow=62, fingers=0.85)
            p.loc("cell", -0.05 + 0.02 * k, -0.10, 0.12 - 0.02 * k)
        else:
            k = (u - 0.78) / 0.22
            arm(p, "L", swing=42 - 24 * k, lift=12, elbow=62 - 30 * k, fingers=0.3)
            p.loc("cell", -0.03, -0.08 + 0.13 * k, 0.10)
        head(p, pitch=16 if 0.2 < u < 0.75 else 4)
        return p
    put("reload", reload_fn, 1.7, events=[("cell_release", 0.48),
                                          ("cell_seat", 1.32), ("ready", 1.66)])

    # --- casts / channel / charge -----------------------------------------
    def cast(kind):
        def f(t):
            u = t / 0.9
            p = combat().copy()
            if kind == "directional":
                arm(p, "L", swing=54 + 52 * u, lift=18, elbow=58, fingers=0.9)
                arm(p, "R", swing=34 + 40 * u, lift=10, elbow=66, fingers=0.7)
                torso(p, twist=22 * u, lean=6)
                look_dir(p, 18, 4)
            elif kind == "ground":
                arm(p, "L", swing=64 * u, lift=10, elbow=40 + 40 * u, fingers=0.8)
                arm(p, "R", swing=20, lift=14, elbow=50, fingers=0.6)
                torso(p, lean=18 * u)
                head(p, pitch=32 * u)
            else:
                arm(p, "L", swing=58 * u, lift=52 * u, elbow=36, fingers=0.9)
                arm(p, "R", swing=46 * u, lift=48 * u, elbow=40, fingers=0.9)
                torso(p, lean=-6 * u)
                head(p, pitch=-12 * u)
            face(p, brow_down_L=0.35, brow_down_R=0.35, jaw_open=0.2 * u)
            return p
        return f
    for nm in ("directional", "ground", "self"):
        put("cast_" + nm, cast(nm), 0.9 if nm != "ground" else 1.1,
            events=[("cast_release", 0.72)])
    put("channel_start", seq([(0, combat()), (0.24, Pose().copy()),
                              (0.52, combat())]), 0.55, events=[("channel_on", 0.3)])
    def channel_fn(t):
        p = combat().copy()
        arm(p, "L", swing=52, lift=20, elbow=70, fingers=0.9)
        arm(p, "R", swing=42, lift=10, elbow=76, fingers=0.8)
        p.loc("pelvis", 0, 0, math.sin(2 * math.pi * t / 1.2) * 0.008)
        face(p, brow_down_L=0.4, brow_down_R=0.4)
        return p
    put("channel_loop", channel_fn, 1.2, True)
    put("channel_end", seq([(0, channel_fn(0)), (0.3, combat())]), 0.45,
        events=[("channel_off", 0.28)])
    put("channel_interrupt", seq([(0, channel_fn(0)),
                                  (0.14, wounded()), (0.34, combat())]), 0.38,
        events=[("interrupt", 0.14)])

    def charge_fn(t, mode):
        u = t / 0.8
        p = combat().copy()
        if mode == "start":
            arm(p, "L", swing=30 + 44 * u, lift=30 * u, elbow=50 + 30 * u, fingers=0.9)
            arm(p, "R", swing=20 + 30 * u, lift=22 * u, elbow=60, fingers=0.8)
            torso(p, lean=-8 * u)
        elif mode == "hold":
            arm(p, "L", swing=70, lift=28, elbow=78, fingers=0.9)
            arm(p, "R", swing=48, lift=20, elbow=76, fingers=0.8)
            torso(p, lean=-6)
            p.loc("pelvis", 0, 0, math.sin(2 * math.pi * t / 1.0) * 0.006)
        elif mode == "release":
            arm(p, "L", swing=70 - 80 * u, lift=28 - 22 * u, elbow=78 - 46 * u, fingers=0.4)
            arm(p, "R", swing=48 - 40 * u, lift=20, elbow=76 - 30 * u, fingers=0.5)
            torso(p, lean=-6 + 26 * u)
        else:
            arm(p, "L", swing=70 * (1 - u), lift=28 * (1 - u), elbow=60, fingers=0.4)
            torso(p, lean=-6 * (1 - u))
        face(p, brow_down_L=0.5, brow_down_R=0.5, jaw_open=0.25 * u)
        return p
    put("charge_start", lambda t: charge_fn(t, "start"), 0.8, events=[("charge_on", 0.75)])
    put("charge_hold", lambda t: charge_fn(t, "hold"), 1.0, True)
    put("charge_release", lambda t: charge_fn(t, "release"), 0.8, events=[("release", 0.42)])
    put("charge_cancel", lambda t: charge_fn(t, "cancel"), 0.5, events=[("cancel", 0.46)])

    # --- deploy / uplink ---------------------------------------------------
    def deploy_fn(t):
        u = t / 1.1
        p = combat().copy()
        if u < 0.5:
            k = u / 0.5
            arm(p, "R", swing=42 + 38 * k, lift=12, elbow=56 + 24 * k, fingers=0.3 + 0.6 * k)
            arm(p, "L", swing=18, lift=14, elbow=40, fingers=0.5)
        else:
            k = (u - 0.5) / 0.5
            arm(p, "R", swing=80 - 46 * k, lift=12, elbow=80 - 46 * k, fingers=0.85 - 0.6 * k)
            p.loc("beacon", 0, -0.02 * u, -0.0 - 0.0 * u)
        torso(p, lean=10 * u)
        head(p, pitch=16 if u < 0.5 else 8)
        return p
    put("deploy", deploy_fn, 1.1, events=[("beacon_release", 0.55), ("deploy_settle", 1.0)])
    def uplink_fn(t, mode):
        p = combat().copy()
        u = t / 1.0
        if mode == "start":
            arm(p, "L", swing=36 + 34 * u, lift=14, elbow=60 + 18 * u, fingers=0.7)
            arm(p, "R", swing=30 + 26 * u, lift=10, elbow=62, fingers=0.6)
        elif mode == "loop":
            arm(p, "L", swing=70, lift=14, elbow=78, fingers=0.8)
            arm(p, "R", swing=56, lift=10, elbow=74, fingers=0.7)
            p.loc("pelvis", 0, 0, math.sin(2 * math.pi * t / 1.4) * 0.005)
        elif mode == "end":
            arm(p, "L", swing=70 - 40 * u, lift=14, elbow=78 - 40 * u, fingers=0.4)
            arm(p, "R", swing=56 - 30 * u, lift=10, elbow=74 - 30 * u, fingers=0.4)
        else:
            arm(p, "L", swing=70 * (1 - u), lift=10, elbow=60, fingers=0.3)
            torso(p, lean=-10 * u)
        head(p, pitch=12)
        face(p, brow_up_L=0.25, brow_up_R=0.25)
        return p
    put("uplink_start", lambda t: uplink_fn(t, "start"), 0.7, events=[("uplink_on", 0.65)])
    put("uplink_loop", lambda t: uplink_fn(t, "loop"), 1.4, True)
    put("uplink_end", lambda t: uplink_fn(t, "end"), 0.5, events=[("uplink_success", 0.45)])
    put("uplink_cancel", lambda t: uplink_fn(t, "cancel"), 0.45, events=[("cancel", 0.42)])

    # --- additive hits -----------------------------------------------------
    for d in ("f", "b", "l", "r"):
        hp = hit_pose(d.upper())
        put("hit_" + d,
            seq([(0, Pose()), (0.08, hp), (0.22, hp), (0.42, Pose())]), 0.42,
            layer="additive", additive=True, events=[("hit", 0.08)])

    # --- stun / knock / prone / sleep -------------------------------------
    def stun(t, mode):
        u = t / 1.0
        p = wounded().copy()
        if mode == "start":
            p = blend(neutral(), p, u)
        elif mode == "loop":
            head(p, yaw=math.sin(2 * math.pi * t / 1.6) * 16, pitch=8)
            p.loc("pelvis", math.sin(2 * math.pi * t / 2.2) * 0.01, 0, 0)
        else:
            p = blend(p, neutral(), u)
        face(p, squint_L=0.5, squint_R=0.5)
        return p
    put("stun_start", lambda t: stun(t, "start"), 0.8)
    put("stun_loop", lambda t: stun(t, "loop"), 1.6, True)
    put("stun_end", lambda t: stun(t, "end"), 0.8)
    put("knockback", seq([(0, neutral()), (0.22, wounded()), (0.9, combat())]), 0.9,
        events=[("impact", 0.18)])
    put("knockup_start", seq([(0, combat()), (0.2, Pose().loc("pelvis", 0, 0, 0.24)),
                              (0.5, air_fn(0))]), 0.5, events=[("launch", 0.2)])
    put("knockup_air", lambda t: fall_fn(t), 0.8, True)
    for nm, front in (("knockdown_front", True), ("knockdown_back", False)):
        put(nm, seq([(0, combat()), (0.28, kneel_pose()),
                     (0.72, prone_pose(front))]), 0.75, events=[("impact", 0.32)])
    for nm, front in (("prone_front", True), ("prone_back", False)):
        def prone_fn(t, f=front):
            p = prone_pose(f)
            p.loc("pelvis", 0, 0, math.sin(2 * math.pi * t / 2.4) * 0.004)
            return p
        put(nm, prone_fn, 2.4, True)
    for nm, front in (("getup_front", True), ("getup_back", False)):
        put(nm, seq([(0, prone_pose(front)), (0.4, kneel_pose()),
                     (0.9, combat())]), 0.95, events=[("plant", 0.42), ("upright", 0.88)])

    def sleep_fn(t, mode):
        u = t / 1.2
        p = prone_pose(False).copy()
        p.loc("pelvis", 0, 0.04, -0.80)
        arm(p, "L", swing=-30, lift=30, elbow=40)
        arm(p, "R", swing=-26, lift=28, elbow=44)
        face(p, blink_L=1, blink_R=1, jaw_open=0.15)
        if mode == "start":
            return blend(combat(), p, u)
        if mode == "end":
            return blend(p, combat(), u)
        p.loc("pelvis", 0, 0.04, -0.80 + math.sin(2 * math.pi * t / 3) * 0.006)
        return p
    put("sleep_start", lambda t: sleep_fn(t, "start"), 1.2)
    put("sleep_loop", lambda t: sleep_fn(t, "loop"), 3.0, True)
    put("sleep_end", lambda t: sleep_fn(t, "end"), 1.2)

    # --- death / respawn ---------------------------------------------------
    for nm, front in (("death_front", True), ("death_back", False)):
        put(nm, seq([(0, combat()), (0.22, hit_pose("F" if front else "B")),
                     (0.9, death_pose(front)), (2.2, death_pose(front))]), 2.2,
            events=[("impact", 0.20), ("settle", 0.95)])
    for nm, front in (("dead_front", True), ("dead_back", False)):
        put(nm, lambda t, f=front: death_pose(f), 0.0, layer="pose")
    put("respawn", seq([(0, death_pose(False)), (0.6, kneel_pose()),
                        (1.4, combat()), (2.0, neutral())]), 2.0,
        events=[("activate", 0.4), ("ready", 1.5)])

    # --- social / dialogue -------------------------------------------------
    put("greet", seq([(0, neutral()), (0.4, Pose().copy()),
                      (0.8, Pose().copy()), (1.5, neutral())]), 1.6,
        events=[("gesture", 0.5)])
    # override greet with a real raised-hand wave
    def greet_fn(t):
        u = t / 1.6
        p = neutral().copy()
        lift = 95 * math.sin(math.pi * min(1, u * 1.3))
        arm(p, "R", swing=24, lift=lift, elbow=50 + 18 * math.sin(u * 18), fingers=0.3)
        head(p, yaw=6 * math.sin(math.pi * u))
        face(p, smile=0.8, brow_up_L=0.3, brow_up_R=0.3)
        return p
    inv["greet"]["fn"] = greet_fn
    def victory_fn(t):
        u = t / 2.2
        p = neutral().copy()
        arm(p, "L", swing=10, lift=150 * min(1, u * 3), elbow=18, fingers=0.2)
        arm(p, "R", swing=10, lift=145 * min(1, u * 3), elbow=22, fingers=0.2)
        p.loc("pelvis", 0, 0, 0.08 * abs(math.sin(u * math.pi * 4)))
        face(p, smile=0.9, cheek_L=0.5, cheek_R=0.5, brow_up_L=0.3, brow_up_R=0.3)
        return p
    put("victory", victory_fn, 2.2, events=[("cheer", 0.5)])
    def defeat_fn(t):
        u = t / 2.0
        p = blend(neutral(), wounded(), min(1, u * 2))
        head(p, pitch=26)
        face(p, frown=0.8, brow_up_L=0.5, brow_up_R=0.4, blink_L=0.5, blink_R=0.5)
        return p
    put("defeat", defeat_fn, 2.0)

    # --- aim grid ----------------------------------------------------------
    for pi, pn in enumerate(("down", "level", "up")):
        for yi, yn in enumerate(("left", "center", "right")):
            put("aim_%s_%s" % (pn, yn), lambda t, p=pi, y=yi: aim_pose(p, y),
                0.0, layer="upperbody", events=[])

    # --- dialogue (filled with real audio alignment) -----------------------
    def dialogue_fn(t, vis=dialogue_visemes or []):
        u = t
        p = combat().copy()
        # emotional shift: focused -> confident -> strained -> relief
        if u < 5.0:
           em = 0.0
        elif u < 10.0:
            em = min(1.0, (u - 5.0) / 2.0)
        elif u < 13.0:
            em = max(0.0, 1.0 - (u - 10.0) / 2.0)
        else:
            em = 0.0
        p = blend(p, neutral(), 0.25)
        arm(p, "L", swing=40 + 18 * math.sin(u * 0.8), lift=16, elbow=60, fingers=0.7)
        arm(p, "R", swing=28 + 14 * math.sin(u * 0.6 + 1.0), lift=10, elbow=58, fingers=0.6)
        if 4.0 < u < 6.5:
            arm(p, "R", swing=20, lift=70 * math.sin((u - 4.0) / 2.5 * math.pi),
                elbow=44, fingers=0.3)
        if 9.0 < u < 12.0:
            arm(p, "L", swing=64, lift=30, elbow=54, fingers=0.85)
        torso(p, lean=4 + 4 * em, twist=5 * math.sin(u * 0.45))
        gaze = math.sin(u * 0.55)
        look_dir(p, gaze * 24, -4 + 6 * math.sin(u * 0.7))
        blink = max(0, 1 - abs((u % 3.8) - 0.12) / 0.09)
        face(p, blink_L=blink, blink_R=blink,
             brow_down_L=0.35 * em, brow_down_R=0.35 * em,
             smile=0.6 * (1 - em), frown=0.6 * em,
             squint_L=0.2 * em, squint_R=0.2 * em)
        for start, end, shape, val in vis:
            if start <= u <= end:
                p.shape(shape, max(p.s.get(shape, 0), val))
                p.shape("jaw_open", max(p.s.get("jaw_open", 0),
                                        0.5 if shape in ("vis_open", "vis_wide") else 0.22))
        return p
    put("dialogue", dialogue_fn, max(12.0, dialogue_frames / 30.0) if dialogue_frames else 15.0,
        events=[("word_%d" % i, t) for i, (t, _e, _w) in enumerate(
            [(x[0], x[1], x[2]) for x in (dialogue_visemes or [])])][:40])

    return inv
