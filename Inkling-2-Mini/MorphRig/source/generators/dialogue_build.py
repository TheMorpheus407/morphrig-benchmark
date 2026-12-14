"""Author the spoken dialogue performance clip from a WAV file.

Usage:
  blender -b --factory-startup -P dialogue_build.py -- <blend_file> <wav_path>
"""
import bpy
import sys
import os
import math
import json
import numpy as np
from mathutils import Vector, Matrix, Euler, Quaternion

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import clip_builder
import poses_build

FPS = 30


def read_audio_duration(wav_path):
    import subprocess
    out = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav_path
    ]).decode().strip()
    return float(out)


def build_dialogue(blend_path, wav_path):
    arm = bpy.data.objects["OperativeSkeleton"]
    # delete stale actions with same name
    for a in list(bpy.data.actions):
        if (a.name == "dialogue" or a.name.startswith("dialogue.")):
            bpy.data.actions.remove(a)
    dur_audio = read_audio_duration(wav_path)
    dur = dur_audio + 0.9  # settle margin
    markers = [(0.02, "speech_start"), (0.45, "emotional_shift"), (0.97, "speech_end")]
    markers = [(int(f * dur * FPS), n) for f, n in markers]
    builder = clip_builder.ClipBuilder(arm, duration=dur, fps=FPS, loop=False, markers=markers, name="dialogue")
    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = builder.n_frames
    scene.frame_set(1)
    n_frames = builder.n_frames

    def envelope(phase):
        env = 1.0 - 0.95 * (smoothstep((phase - 0.42) / 0.02) * (1.0 - smoothstep((phase - 0.58) / 0.02)))
        return env

    def smoothstep(t):
        t = max(0.0, min(1.0, t))
        return t * t * (3 - 2 * t)

    def phase_of(f):
        return f / n_frames

    def pose_fn(f, builder):
        phase = phase_of(f)
        t = phase * 2 * math.pi

        # speech envelope shape
        if phase < 0.03:
            env = smoothstep(phase / 0.03)
        elif phase > 0.95:
            env = 1.0 - smoothstep((phase - 0.95) / 0.05)
        else:
            env = 1.0
        # sentence pause around 46%-56%
        pause_env = 1.0 - 0.85 * (smoothstep((phase - 0.42) / 0.015) * (1.0 - smoothstep((phase - 0.56) / 0.015)))
        env = env * pause_env

        # emotional shift: confidence early -> concern mid -> focus late
        if phase < 0.48:
            # joy/confidence: slight smile through jaw open, brow neutral
            joy = smoothstep(phase / 0.14)
            brow_l = brow_r = -0.06 * joy  # brow raise (slight)
            jaw_freq = 6.2
        elif phase < 0.72:
            # concern: brow furrow, head lower
            s = smoothstep((phase - 0.48) / 0.12)
            brow_l = brow_r = 0.18 * s  # furrow
            jaw_freq = 5.0
        else:
            # focus
            s = smoothstep((phase - 0.72) / 0.12)
            brow_l = brow_r = 0.05 - 0.05 * s  # neutral
            jaw_freq = 7.0

        # jaw oscillation
        if env > 0.02:
            jaw_drive = math.sin(phase * FPS * 2 * math.pi / 60.0 * jaw_freq)
            jaw_open = 0.08 + env * 0.34 * abs(jaw_drive)
        else:
            jaw_open = 0.04

        # breath
        breath = math.sin(t * 1.5)

        # head: sway + nod
        head_pitch = 0.06 + 0.05 * breath * (1.0 if phase < 0.48 else 0.6)
        head_yaw = 0.05 * math.sin(t * 0.8 + 0.5)
        head_roll = 0.02 * math.sin(t * 0.6)

        # chest/back
        chest_lean = 0.10 + 0.03 * breath

        # arms: mostly relaxed, hand gesture at 38%
        if phase < 0.38:
            upper_l = (-0.05, 0, 0)
            upper_r = (-0.05, 0, 0)
            lower_l = (-0.40, 0, 0)
            lower_r = (-0.40, 0, 0)
        elif phase < 0.55:
            s = smoothstep((phase - 0.38) / 0.10)
            # right hand gesture up
            upper_r = (-0.75 * s, 0, 0)
            lower_r = (-0.50 * s, 0, 0)
            upper_l = (-0.05, 0, 0)
            lower_l = (-0.40, 0, 0)
        elif phase < 0.70:
            s = smoothstep((phase - 0.55) / 0.12)
            upper_r = (-0.75 + 0.55 * s, 0, 0)
            lower_r = (-0.50 + 0.30 * s, 0, 0)
            upper_l = (-0.05, 0, 0)
            lower_l = (-0.40, 0, 0)
        else:
            upper_l = (-0.08, 0, 0)
            upper_r = (-0.08, 0, 0)
            lower_l = (-0.40, 0, 0)
            lower_r = (-0.40, 0, 0)

        # gaze shift: slight eye yaw mid-speech
        look_yaw = 0.0
        if 0.42 < phase < 0.60:
            look_yaw = -0.35 * math.sin((phase - 0.42) / 0.18 * math.pi)

        # pelvis stays planted
        pelvis_z = 0.92 + 0.008 * breath

        poses_build.set_static_pose(
            builder,
            chest_lean=chest_lean,
            head_pitch=head_pitch,
            head_yaw=head_yaw,
            head_roll=head_roll,
            jaw=jaw_open,
            clav_l=(0, 0, 0), clav_r=(0, 0, 0),
            upper_arm_l=upper_l, upper_arm_r=upper_r,
            lower_arm_l=lower_l, lower_arm_r=lower_r,
            hand_l=(0, 0, 0), hand_r=(0, 0, 0),
            brow={"l": (brow_l, 0, 0), "r": (brow_r, 0, 0)},
            lid=None,
            thigh_l=(-0.06, 0, 0), thigh_r=(-0.06, 0, 0),
            shin_l=(0.18, 0, 0), shin_r=(0.18, 0, 0),
            pelvis_z=(0, 0, pelvis_z),
            eye_yaw=(head_pitch * 0.3, head_yaw + look_yaw, 0),
        )

    action = builder.build(pose_fn)
    return builder, action, dur_audio


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    blend = argv[0]
    wav = argv[1]
    bpy.ops.wm.open_mainfile(filepath=blend)
    builder, action, audio_dur = build_dialogue(blend, wav)
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    print("DIALOGUE BUILT:", action.name, "frames:", action.frame_end, "audio_dur:", audio_dur)


if __name__ == "__main__":
    main()


def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)
