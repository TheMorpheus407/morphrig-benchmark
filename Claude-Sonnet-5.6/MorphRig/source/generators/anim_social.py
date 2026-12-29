"""Greeting, victory, defeat and the spoken dialogue performance (synchronised to the generated audio)."""
import json
import math
import os
from mathutils import Vector

import mg_morphs
from anim_core import merge
from anim_poses import RELAXED, COMBAT, hand, foot, ANKLE
from anim_clip import Clip, sstep, lerp
from anim_util import sample

TAU = 2 * math.pi
HERE = os.path.dirname(os.path.abspath(__file__))
ALIGNMENT = os.path.join(HERE, "..", "audio", "dialogue_alignment.json")


def add3(a, b):
    return tuple(x + y for x, y in zip(a, b))


def P(base=COMBAT, **kw):
    return merge(base, kw)


def keyed(cid, keys, events=(), **kw):
    c = Clip(cid, keys[-1][0], **kw)
    for f, p, e in keys:
        c.key(f, p, e)
    for f, n in events:
        c.event(f, n)
    return c


def greet():
    stand = P(pelvis=(0.0, 0.0, -0.07), pelvis_rot=(1, -10, -1.5), spine=(2, 4, 1), chest=(-2, 4, 1),
              head=(-2, 4, -6), hand_r=hand((-0.25, -0.08, 0.93), (-0.05, -0.2, -1), (1, 0.15, 0)),
              fingers_r=dict(curl=0.25), face={"exp_joy": 0.45})
    up = merge(stand, dict(clav_l=(10, 0), hand_l=hand((0.33, -0.20, 1.64), (0.05, -0.1, 1.0), (0.0, -1.0, -0.05),
                                                       elbow=(1.0, 0.2, -0.6)),
                           fingers_l=dict(curl=0.0, spread=0.55, thumb_out=0.4),
                           head=(-3, 6, -9), eyes=(4, -2), face={"exp_joy": 0.85}))

    def wave(dx, tilt):
        return merge(up, dict(hand_l=hand((0.33 + dx, -0.20, 1.65), (tilt, -0.1, 1.0), (0.0, -1.0, -0.05),
                                          elbow=(1.0, 0.2, -0.6))))
    nod = merge(wave(0.0, 0.0), dict(head=(9, 4, -7), face={"exp_joy": 1.0}))
    c = keyed("greet", [(0, COMBAT, "inout"), (12, up, None), (18, wave(0.055, 0.34), None),
                        (24, wave(-0.045, -0.30), None), (30, wave(0.050, 0.30), None), (37, nod, None),
                        (44, merge(up, dict(face={"exp_joy": 0.7})), "inout"), (62, COMBAT, None)],
              events=[(12, "greet_visible")], entry="ready", exit="ready")
    c.feet_planted()
    return c


def victory():
    gather = P(pelvis=(0.0, 0.03, -0.17), pelvis_rot=(8, -10, 0), spine=(14, 4, 0), head=(6, 6, 0),
               hand_r=hand((-0.14, -0.22, 1.05), (0.1, -0.7, -0.7), (1, 0, 0)),
               hand_l=hand((0.14, -0.28, 1.10), (-0.1, -0.7, -0.7), (-1, 0, 0)), fingers_l=dict(curl=1.0),
               fingers_r=dict(curl=0.8), face={"exp_focus": 0.7, "mouthPress": 0.4})
    peak = P(pelvis=(0.0, -0.01, -0.035), pelvis_rot=(-3, -12, 0), spine=(-7, 4, 0), chest=(-8, 6, 0),
             head=(-13, 6, -3), clav_r=(20, 0), clav_l=(6, 6), blade=1.0,
             hand_r=hand((-0.30, -0.10, 1.97), (-0.1, -0.1, 0.99), (1.0, 0.05, 0.1), elbow=(-1, 0.2, 0.0)),
             hand_l=hand((0.27, -0.27, 1.40), (-0.12, -0.5, 0.86), (-0.92, 0.3, 0.05), elbow=(0.9, 0.3, -0.6)),
             fingers_l=dict(curl=1.0, thumb=-0.1), fingers_r=dict(curl=0.7),
             face={"exp_joy": 1.0, "jawOpen": 0.34, "browOuterUp_L": 0.6})
    bounce = merge(peak, dict(pelvis=(0.0, 0.0, -0.085), head=(-7, 8, 2),
                              hand_r=hand((-0.32, -0.12, 1.88), (-0.1, -0.15, 0.98), (1.0, 0.05, 0.1),
                                          elbow=(-1, 0.3, -0.1)),
                              hand_l=hand((0.25, -0.23, 1.27), (-0.12, -0.65, 0.75), (-0.92, 0.3, 0.05),
                                          elbow=(0.8, 0.6, -0.4)), face={"exp_joy": 0.9, "jawOpen": 0.2}))
    pump = merge(peak, dict(hand_l=hand((0.28, -0.28, 1.52), (-0.1, -0.45, 0.89), (-0.92, 0.3, 0.05),
                                        elbow=(0.9, 0.3, -0.6)), head=(-12, 0, -4), eyes=(-6, 0)))
    lower = P(pelvis=(0.0, 0.0, -0.06), pelvis_rot=(2, -12, 0), head=(-6, 8, -4), blade=0.0,
              hand_r=hand((-0.27, -0.16, 1.14), (0.15, -0.85, 0.3), (0.85, 0.0, -0.5)),
              hand_l=hand((0.24, -0.30, 1.28), (-0.25, -0.65, 0.7), (-0.85, 0.45, 0.1), elbow=(0.9, 0.3, -0.5)),
              fingers_l=dict(curl=1.0), face={"exp_joy": 0.8, "browOuterUp_R": 0.5})
    c = keyed("victory", [(0, COMBAT, "inout"), (10, gather, "accel"), (19, peak, "out"), (27, bounce, None),
                          (34, pump, None), (42, bounce, None), (50, peak, "inout"), (64, lower, "inout"),
                          (80, COMBAT, None)], events=[(19, "celebrate")], entry="ready", exit="ready")
    c.feet_planted()
    return c


def defeat():
    slump = P(pelvis=(0.0, 0.01, -0.12), pelvis_rot=(6, -8, 0), spine=(17, 2, 0), chest=(8, 0, 0), neck=(10, 0, 0),
              head=(22, 2, 0), clav_l=(-7, 8), clav_r=(-7, 8), eyes=(0, 14),
              hand_l=hand((0.235, -0.15, 0.87), (0.0, -0.2, -1), (-0.9, 0.3, 0)),
              hand_r=hand((-0.245, -0.14, 0.87), (0.0, -0.2, -1), (0.9, 0.3, 0)),
              fingers_l=dict(curl=0.3), fingers_r=dict(curl=0.3), face={"exp_concern": 0.8})
    sigh = merge(slump, dict(chest=(1, 0, 0), clav_l=(4, 4), clav_r=(4, 4), head=(12, 0, 0),
                             face={"exp_concern": 0.7, "jawOpen": 0.2, "mouthFunnel": 0.3, "blink_L": 0.6,
                                   "blink_R": 0.6}))
    brow = merge(slump, dict(head=(18, -6, -5), neck=(8, 0, 0),
                             hand_r=hand((-0.035, -0.19, 1.515), (0.75, -0.05, 0.66), (0.25, 0.97, -0.05),
                                         elbow=(-0.9, -0.35, -0.5)),
                             fingers_r=dict(curl=0.15, spread=0.1),
                             face={"exp_concern": 1.0, "blink_L": 1.0, "blink_R": 1.0}))
    shake1 = merge(brow, dict(head=(16, 10, -3), face={"exp_concern": 0.9, "blink_L": 0.8, "blink_R": 0.8}))
    shake2 = merge(brow, dict(head=(17, -13, -6)))
    away = P(pelvis=(-0.02, 0.0, -0.09), pelvis_rot=(3, -20, -2), spine=(8, -6, 0), head=(8, -30, 6), neck=(4, -8, 0),
             eyes=(-12, 8), hand_l=hand((0.24, -0.10, 0.90), (0.0, -0.2, -1), (-1, 0.1, 0)),
             hand_r=hand((-0.25, -0.08, 0.90), (0.0, -0.2, -1), (1, 0.1, 0)), fingers_l=dict(curl=0.75),
             fingers_r=dict(curl=0.8), face={"exp_concern": 0.8, "mouthPress": 0.6, "mouthFrown_L": 0.3})
    c = keyed("defeat", [(0, COMBAT, "inout"), (16, slump, "inout"), (25, sigh, "inout"), (38, brow, "inout"),
                         (45, shake1, None), (52, shake2, None), (59, brow, "inout"), (72, away, "inout"),
                         (90, COMBAT, None)], events=[(16, "defeat_visible")], entry="ready", exit="ready")
    c.blinks = False
    c.feet_planted()
    return c


# ---------------------------------------------------------------- dialogue
BASE = P(RELAXED, pelvis=(0.0, 0.0, -0.03), pelvis_rot=(0, -6, -1), spine=(1, 3, 1), chest=(-1, 3, 0),
         head=(-1, 3, 0), foot_l=foot((0.130, -0.055, ANKLE), yaw=9), foot_r=foot((-0.135, 0.070, ANKLE), yaw=-18),
         face={}, eyes=(0, -1))


def body_keys(t2f):
    """Gestures placed on the words of the line (times in seconds)."""
    hold = P(BASE, pelvis=(0.0, -0.012, -0.045), chest=(1, 4, 0), head=(3, 2, 0),
             hand_l=hand((0.22, -0.37, 1.43), (0.0, -0.12, 0.99), (0.05, -0.99, -0.12), elbow=(0.9, 0.3, -0.5)),
             fingers_l=dict(curl=0.0, spread=0.55, thumb_out=0.35))
    point = P(BASE, pelvis_rot=(0, 4, -1), chest=(0, 12, 0), head=(1, 22, 0),
              hand_l=hand((0.56, -0.24, 1.36), (0.90, -0.43, 0.05), (0.0, 0.1, -0.99), elbow=(0.5, 0.7, -0.5)),
              fingers_l=dict(curl=0.92, index=-0.92, thumb=-0.5))
    console = P(BASE, pelvis=(0.0, 0.0, -0.045), chest=(5, -2, 0), head=(18, 8, 0), neck=(6, 0, 0),
                hand_l=hand((0.06, -0.31, 1.24), (-0.9, -0.38, 0.15), (0.05, -0.4, -0.91), elbow=(0.9, 0.3, -0.35)),
                hand_r=hand((-0.13, -0.38, 1.34), (0.6, 0.0, -0.8), (0.25, 0.94, 0.2), elbow=(-0.9, 0.4, -0.3)),
                fingers_r=dict(curl=0.7, index=-0.65, thumb=-0.3))
    stable = merge(console, dict(head=(-2, 2, 2),
                                 hand_r=hand((-0.19, -0.35, 1.26), (0.1, -0.9, 0.1), (0.3, 0.0, -0.95),
                                             elbow=(-0.9, 0.4, -0.35)),
                                 fingers_r=dict(curl=0.15, spread=0.5)))
    freeze = P(BASE, pelvis=(0.0, 0.015, -0.05), pelvis_rot=(2, -8, 0), spine=(-2, 0, 0), head=(-7, -4, -5),
               hand_l=hand((0.27, -0.21, 1.17), (0.1, -0.85, 0.3), (-0.3, -0.2, -0.93)),
               hand_r=hand((-0.27, -0.20, 1.14), (-0.1, -0.85, 0.2), (0.3, -0.2, -0.93)),
               fingers_l=dict(curl=0.1, spread=0.4), fingers_r=dict(curl=0.15, spread=0.3))
    ear = P(BASE, pelvis=(0.0, -0.005, -0.055), chest=(5, -6, -3), head=(9, -12, -10), neck=(4, -4, -3),
            hand_r=hand((-0.205, -0.085, 1.560), (0.05, 0.20, 0.92), (0.93, 0.15, -0.36), elbow=(-0.8, -0.35, -0.6)),
            hand_l=hand((0.24, -0.22, 1.08), (0.05, -0.7, -0.6), (-0.8, 0.0, -0.6)),
            fingers_r=dict(curl=0.25, index=-0.1, spread=0.1))
    alarm = P(BASE, pelvis=(0.0, -0.035, -0.075), pelvis_rot=(5, -2, 0), spine=(7, 4, 0), chest=(4, 4, 0),
              head=(-4, 12, 4),
              hand_l=hand((0.36, -0.35, 1.25), (0.3, -0.92, 0.25), (-0.25, -0.2, -0.95), elbow=(0.9, 0.4, -0.4)),
              hand_r=hand((-0.36, -0.33, 1.22), (-0.3, -0.92, 0.25), (0.25, -0.2, -0.95), elbow=(-0.9, 0.4, -0.4)),
              fingers_l=dict(curl=0.05, spread=0.8), fingers_r=dict(curl=0.05, spread=0.8))
    close = P(BASE, pelvis=(0.0, -0.02, -0.04), chest=(2, 0, 0), head=(2, 0, 3),
              hand_l=hand((0.17, -0.40, 1.27), (-0.15, -0.6, 0.78), (-0.2, 0.8, 0.55), elbow=(0.9, 0.3, -0.5)),
              hand_r=hand((-0.29, -0.13, 0.96), (-0.12, -0.3, -0.95), (1, 0.1, 0)),
              fingers_l=dict(curl=0.25, spread=0.2))
    beckon = merge(close, dict(hand_l=hand((0.12, -0.30, 1.33), (-0.2, -0.05, 0.98), (-0.1, 0.99, 0.0),
                                           elbow=(0.9, 0.3, -0.5)), fingers_l=dict(curl=0.55)))
    reroute = merge(console, dict(head=(22, 6, 0), chest=(8, -2, 0),
                                  hand_r=hand((-0.075, -0.385, 1.33), (0.65, -0.05, -0.76), (0.25, 0.94, 0.2),
                                              elbow=(-0.9, 0.4, -0.3))))
    swipe = merge(console, dict(head=(19, 9, 0),
                                hand_r=hand((-0.165, -0.40, 1.34), (0.55, -0.1, -0.83), (0.25, 0.94, 0.2),
                                            elbow=(-0.9, 0.4, -0.3))))
    byhand = P(BASE, chest=(0, 0, 0), head=(-3, 2, 0),
               hand_r=hand((-0.19, -0.33, 1.27), (0.15, -0.55, 0.82), (0.45, 0.82, 0.35), elbow=(-0.9, 0.2, -0.4)),
               hand_l=hand((0.20, -0.20, 1.06), (-0.2, -0.6, -0.75), (-0.8, 0, -0.6)),
               fingers_r=dict(curl=0.05, spread=0.7))
    fist = P(BASE, pelvis=(0.0, -0.025, -0.055), pelvis_rot=(3, -10, 0), chest=(3, 6, 0), head=(5, 6, 0),
             hand_r=hand((-0.13, -0.34, 1.34), (0.25, -0.35, 0.90), (0.35, 0.90, 0.25), elbow=(-0.9, 0.3, -0.5)),
             fingers_r=dict(curl=1.0, thumb=-0.1), fingers_l=dict(curl=0.6))
    punct = merge(fist, dict(head=(12, 4, 0), chest=(6, 6, 0),
                             hand_r=hand((-0.14, -0.37, 1.24), (0.25, -0.5, 0.83), (0.35, 0.83, 0.43),
                                         elbow=(-0.9, 0.3, -0.5))))
    rest = P(BASE, chest=(-3, 4, 0), head=(-5, 5, -3), hand_r=hand((-0.29, -0.07, 0.96), (-0.12, -0.3, -0.95), (1, 0, 0)))
    timeline = [(0.0, BASE), (0.25, BASE), (0.75, hold), (1.05, hold), (1.40, point), (1.85, point), (2.35, console),
                (3.10, console), (3.75, stable), (4.45, stable), (4.95, freeze), (5.45, freeze), (5.95, ear),
                (7.05, ear), (7.65, alarm), (8.35, alarm), (9.05, close), (9.45, beckon), (9.80, close),
                (10.30, reroute), (10.75, swipe), (11.05, reroute), (11.55, byhand), (11.95, byhand),
                (12.55, fist), (13.05, punct), (13.40, fist), (13.90, punct), (14.45, rest)]
    keys = [(t2f(t), p, None) for t, p in timeline]
    return keys


GAZE = [  # time, (yaw, pitch): + yaw = character's left, + pitch = down
    (0.0, (0, 0)), (1.15, (0, 0)), (1.35, (20, 2)), (1.90, (16, 2)), (2.15, (8, 14)), (3.40, (6, 16)),
    (3.70, (0, -1)), (4.90, (0, -2)), (5.10, (-16, -6)), (5.55, (15, -4)), (6.05, (-12, 8)), (7.20, (-8, 10)),
    (7.55, (14, 0)), (8.00, (-14, -3)), (8.45, (8, 0)), (9.00, (0, 0)), (10.20, (0, 0)), (10.40, (9, 17)),
    (11.15, (11, 15)), (11.50, (0, 0)), (12.90, (0, -1)), (15.2, (0, 0)),
]
BLINKS = [0.18, 2.02, 4.58, 7.38, 8.80, 11.86, 14.62]
NODS = [("left", 6.0), ("stable", 5.0), ("wrong", 4.0), ("jamming", 5.0), ("close", 3.5), ("hand", 4.5),
        ("not", 6.5), ("tonight", 8.0)]
# brows / eyes / cheeks per mood (mouth shapes come from the visemes)
MOODS = {
    "rest": {},
    "command": {"browDown_L": 0.35, "browDown_R": 0.35, "squint_L": 0.22, "squint_R": 0.22},
    "confident": {"browOuterUp_R": 0.45, "cheekRaise_L": 0.22, "cheekRaise_R": 0.25, "mouthSmile_L": 0.14,
                  "mouthSmile_R": 0.22},
    "concern": {"browInnerUp": 0.95, "browDown_L": 0.20, "browDown_R": 0.20, "wide_L": 0.18, "wide_R": 0.18,
                "mouthFrown_L": 0.25, "mouthFrown_R": 0.22},
    "alarm": {"browInnerUp": 0.70, "browOuterUp_L": 0.75, "browOuterUp_R": 0.75, "wide_L": 0.75, "wide_R": 0.75,
              "noseSneer_L": 0.15},
    "resolve": {"browDown_L": 0.42, "browDown_R": 0.42, "squint_L": 0.28, "squint_R": 0.28},
    "determined": {"browDown_L": 0.72, "browDown_R": 0.72, "squint_L": 0.38, "squint_R": 0.38, "noseSneer_L": 0.22,
                   "noseSneer_R": 0.18},
    "after": {"mouthSmile_L": 0.30, "mouthSmile_R": 0.48, "cheekRaise_R": 0.35, "browOuterUp_R": 0.30,
              "squint_L": 0.12, "squint_R": 0.12},
}


def track(points, t):
    if t <= points[0][0]:
        return points[0][1]
    for (ta, a), (tb, b) in zip(points, points[1:]):
        if ta <= t <= tb:
            u = sstep(ta, tb, t)
            return tuple(x + (y - x) * u for x, y in zip(a, b))
    return points[-1][1]


def viseme_weights(phones, t):
    """Raised-cosine co-articulation window around every phoneme."""
    out = {}
    for ph, a, b in phones:
        sym = ph.replace("ː", "").replace("ʲ", "")
        vis = mg_morphs.PHONEME_VISEME.get(sym) or mg_morphs.PHONEME_VISEME.get(sym[:1])
        if vis is None:
            continue
        closure = vis in ("vis_PP", "vis_FF")
        lead, tail = (0.055, 0.045) if closure else (0.065, 0.060)
        mid = (a + b) / 2
        if t < a - lead or t > b + tail:
            continue
        if t < a:
            w = sstep(a - lead, a + 0.01, t)
        elif t > b:
            w = 1 - sstep(b - 0.01, b + tail, t)
        else:
            w = 1.0 if closure else 0.82 + 0.18 * math.cos(min(1.0, abs(t - mid) / max(1e-3, (b - a) / 2)) * 1.4)
        if ph.startswith("ə") or ph == "h":
            w *= 0.6
        out[vis] = max(out.get(vis, 0.0), w)
    # lip closures win over the neighbouring open shapes
    hard = max(out.get("vis_PP", 0.0), out.get("vis_FF", 0.0) * 0.9)
    for k in list(out):
        if k not in ("vis_PP", "vis_FF"):
            out[k] *= 1.0 - 0.85 * hard
    total = sum(out.values())
    if total > 1.0:
        out = {k: v / total for k, v in out.items()}
    return out


def dialogue():
    with open(ALIGNMENT) as fh:
        al = json.load(fh)
    fps = 30
    frames = int(round(al["duration"] * fps))
    t2f = lambda t: min(frames, max(0, int(round(t * fps))))
    keys = body_keys(t2f)
    keys.append((frames, keys[-1][1], None))
    phones, words = [], []
    for s in al["sentences"]:
        for w in s["words"]:
            words.append((w["word"].lower().strip(".!?,'"), w["start"], w["end"]))
            for p in w["phonemes"]:
                phones.append((p["p"], p["start"], p["end"]))
    env = al["envelope"]
    mood_track = [(0.0, "rest")]
    for s in al["sentences"]:
        mood_track.append((s["start"] - 0.12, s["mood"]))
    mood_track.append((al["sentences"][-1]["end"] + 0.15, "after"))

    def mood_at(t):
        cur, prev, since = "rest", "rest", -1.0
        for when, name in mood_track:
            if t >= when:
                prev, cur, since = cur, name, when
        u = sstep(since, since + 0.32, t) if since >= 0 else 1.0
        out = {}
        for k in set(MOODS[prev]) | set(MOODS[cur]):
            out[k] = MOODS[prev].get(k, 0.0) * (1 - u) + MOODS[cur].get(k, 0.0) * u
        return out

    nods = []
    for word, depth in NODS:
        for w, a, b in words:
            if w.startswith(word):
                nods.append((a + 0.05, depth))
                break
    clip = Clip("dialogue", frames, entry="ready", exit="ready")
    clip.decimate = True
    clip.blinks = False
    for f in range(frames + 1):
        t = f / fps
        pose = sample(keys, f)
        face = dict(mood_at(t))
        vis = viseme_weights(phones, t)
        loud = env[min(len(env) - 1, int(t * al["envelope_rate"]))]
        for k, v in vis.items():
            face[k] = round(v, 3)
        openness = vis.get("vis_AA", 0) + 0.6 * vis.get("vis_E", 0) + 0.7 * vis.get("vis_OH", 0)
        face["jawOpen"] = round(0.16 * openness * max(0.0, loud - 0.25), 3)
        blink = 0.0
        for b in BLINKS:
            if -0.07 <= t - b <= 0.11:
                blink = max(blink, sstep(b - 0.07, b, t) * (1 - sstep(b + 0.03, b + 0.11, t)))
        face["blink_L"] = face["blink_R"] = round(blink, 3)
        pose["face"] = face
        gaze = track(GAZE, t)
        micro = 0.7 * math.sin(t * 7.3) * math.sin(t * 2.9)
        pose["eyes"] = (gaze[0] + micro, gaze[1] + 0.5 * math.sin(t * 5.1))
        hp, hy, hr = pose.get("head", (0, 0, 0))
        nod = sum(d * math.exp(-((t - at - 0.06) / 0.11) ** 2) for at, d in nods)
        nod -= sum(0.45 * d * math.exp(-((t - at + 0.13) / 0.10) ** 2) for at, d in nods)
        breath = math.sin(TAU * t / 3.4)
        pose["head"] = (hp + nod + 0.9 * math.sin(t * 2.3) * loud, hy + gaze[0] * 0.18 + 1.4 * math.sin(t * 1.7) * loud,
                        hr + 1.0 * math.sin(t * 1.3))
        cp, cy, cr = pose.get("chest", (0, 0, 0))
        pose["chest"] = (cp - 0.8 * breath, cy, cr)
        clip.key(f, pose, "linear")
    clip.feet_planted()
    clip.event(0, "audio_start")
    for s in al["sentences"]:
        clip.event(t2f(s["start"]), "line_" + s["mood"])
    clip.notes = ("%.2f s performance to source/audio/dialogue.wav (%s); visemes from per-phoneme timings"
                  % (al["duration"], al["voice"]))
    clip.interrupt = "movement, actions or disables stop the line and its audio"
    return clip


def build(ctx):
    return [greet(), victory(), defeat(), dialogue()]
