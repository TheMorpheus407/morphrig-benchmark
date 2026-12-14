"""Author the locomotion gaits (walk/run/sprint) for the Operative."""
import sys
import os
import math

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
from mathutils import Vector, Euler

import gait_gen
import pose_applier
import clip_builder

FPS = 30


def build_gait_action(arm, name, dir_code, kind, speed_scale=1.0, duration=1.0, fps=FPS):
    """Build a walk/run/sprint clip."""
    builder = clip_builder.ClipBuilder(arm, duration=duration, fps=fps, loop=True, name=name)
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = builder.n_frames
    scene.frame_set(1)

    n_frames = builder.n_frames

    def pose_fn(f, builder):
        phase = f / n_frames
        gait = gait_gen.gait_state(phase, dir_code, kind, speed_scale=speed_scale)
        pose_applier.set_full_pose(builder, gait)

    action = builder.build(pose_fn)
    return builder, action


def build_all_gaits(arm):
    """Build walk/run/sprint and return list of (name, action)."""
    walks = {
        "walk_f": ("f", "walk", 1.0, 1.05),
        "walk_fl": ("fl", "walk", 1.0, 1.05),
        "walk_l": ("l", "walk", 1.0, 1.05),
        "walk_bl": ("bl", "walk", 1.0, 1.05),
        "walk_b": ("b", "walk", 1.0, 1.05),
        "walk_br": ("br", "walk", 1.0, 1.05),
        "walk_r": ("r", "walk", 1.0, 1.05),
        "walk_fr": ("fr", "walk", 1.0, 1.05),
    }
    runs = {
        "run_f": ("f", "run", 1.15, 0.72),
        "run_fl": ("fl", "run", 1.15, 0.72),
        "run_l": ("l", "run", 1.15, 0.72),
        "run_bl": ("bl", "run", 1.15, 0.72),
        "run_b": ("b", "run", 1.15, 0.72),
        "run_br": ("br", "run", 1.15, 0.72),
        "run_r": ("r", "run", 1.15, 0.72),
        "run_fr": ("fr", "run", 1.15, 0.72),
    }
    results = []
    for name, (dc, kind, ss, dur) in walks.items():
        b, a = build_gait_action(arm, name, dc, kind, ss, dur)
        results.append((name, a))
    for name, (dc, kind, ss, dur) in runs.items():
        b, a = build_gait_action(arm, name, dc, kind, ss, dur)
        results.append((name, a))
    # sprint
    b, a = build_gait_action(arm, "sprint_f", "f", "sprint", 1.3, 0.5)
    results.append(("sprint_f", a))
    return results
