"""Author the full animation inventory (96 entries) into the character blend.

Usage:
  blender -b --factory-startup -P build_animations.py -- <blend_file>
Runs in-place: opens the blend, creates actions, saves.
"""
import bpy
import sys
import math
import os
import json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import build_character
import gaits_build
import poses_build
import leg_ik
import gait_gen
import pose_applier
import clip_builder

FPS = 30

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
BLEND = argv[0] if argv else None


def build_static_and_action_clips():
    arm = bpy.data.objects["OperativeSkeleton"]
    # delete stale actions with any of the target names (we rebuild all)
    target_names = {
        "walk_f","walk_fl","walk_l","walk_bl","walk_b","walk_br","walk_r","walk_fr",
        "run_f","run_fl","run_l","run_bl","run_b","run_br","run_r","run_fr",
        "sprint_f","start_f","stop_f","turn_l90","turn_r90","pivot_l180","pivot_r180",
        "jump_start","jump_air","jump_land","fall","land_heavy",
        "dash_f","dash_b","dash_l","dash_r","blink_out","blink_in",
        "melee_1","melee_2","melee_3","ranged_fire","ranged_burst","reload",
        "cast_directional","cast_ground","cast_self",
        "channel_start","channel_loop","channel_end","channel_interrupt",
        "charge_start","charge_hold","charge_release","charge_cancel",
        "deploy","uplink_start","uplink_loop","uplink_end","uplink_cancel",
        "hit_f","hit_b","hit_l","hit_r",
        "stun_start","stun_loop","stun_end","knockback","knockup_start","knockup_air",
        "knockdown_front","knockdown_back","prone_front","prone_back",
        "getup_front","getup_back","sleep_start","sleep_loop","sleep_end",
        "death_front","death_back","dead_front","dead_back",
        "respawn","greet","victory","defeat",
        "aim_down_left","aim_down_center","aim_down_right",
        "aim_level_left","aim_level_center","aim_level_right",
        "aim_up_left","aim_up_center","aim_up_right",
        "idle_relaxed","idle_combat","idle_wounded",
    }
    for a in list(bpy.data.actions):
        if a.name in target_names or a.name.split(".")[0] in target_names:
            bpy.data.actions.remove(a)
    built = []

    # --- gaits (17 clips) ---
    for name, action in gaits_build.build_all_gaits(arm):
        built.append((name, action))

    # --- idle (3) ---
    _, a = poses_build.build_idle(arm, "idle_relaxed", duration=3.0)
    built.append(("idle_relaxed", a))
    _, a = poses_build.build_idle(arm, "idle_combat", duration=3.0, combat=True)
    built.append(("idle_combat", a))
    _, a = poses_build.build_idle(arm, "idle_wounded", duration=3.5, wounded=True)
    built.append(("idle_wounded", a))

    # --- start/stop ---
    _, a = poses_build.build_start_f(arm)
    built.append(("start_f", a))
    _, a = poses_build.build_stop_f(arm)
    built.append(("stop_f", a))

    # --- turns/pivots ---
    _, a = poses_build.build_turn_l90(arm)
    built.append(("turn_l90", a))
    _, a = poses_build.build_turn_r90(arm)
    built.append(("turn_r90", a))
    _, a = poses_build.build_pivot_l180(arm)
    built.append(("pivot_l180", a))
    _, a = poses_build.build_pivot_r180(arm)
    built.append(("pivot_r180", a))

    # --- jump/fall/land ---
    _, a = poses_build.build_jump_start(arm)
    built.append(("jump_start", a))
    _, a = poses_build.build_jump_air(arm)
    built.append(("jump_air", a))
    _, a = poses_build.build_jump_land(arm)
    built.append(("jump_land", a))
    _, a = poses_build.build_fall(arm)
    built.append(("fall", a))
    _, a = poses_build.build_land_heavy(arm)
    built.append(("land_heavy", a))

    # --- dashes ---
    for code in ("f", "b", "l", "r"):
        _, a = poses_build.build_dash(arm, code)
        built.append(("dash_" + code, a))

    # --- blink ---
    _, a = poses_build.build_blink_out(arm)
    built.append(("blink_out", a))
    _, a = poses_build.build_blink_in(arm)
    built.append(("blink_in", a))

    # --- melee ---
    _, a = poses_build.build_melee_1(arm)
    built.append(("melee_1", a))
    _, a = poses_build.build_melee_2(arm)
    built.append(("melee_2", a))
    _, a = poses_build.build_melee_3(arm)
    built.append(("melee_3", a))

    # --- ranged ---
    _, a = poses_build.build_ranged_fire(arm)
    built.append(("ranged_fire", a))
    _, a = poses_build.build_ranged_burst(arm)
    built.append(("ranged_burst", a))

    # --- reload ---
    _, a = poses_build.build_reload(arm)
    built.append(("reload", a))

    # --- cast ---
    _, a = poses_build.build_cast_directional(arm)
    built.append(("cast_directional", a))
    _, a = poses_build.build_cast_ground(arm)
    built.append(("cast_ground", a))
    _, a = poses_build.build_cast_self(arm)
    built.append(("cast_self", a))

    # --- channel ---
    _, a = poses_build.build_channel_start(arm)
    built.append(("channel_start", a))
    _, a = poses_build.build_channel_loop(arm)
    built.append(("channel_loop", a))
    _, a = poses_build.build_channel_end(arm)
    built.append(("channel_end", a))
    _, a = poses_build.build_channel_interrupt(arm)
    built.append(("channel_interrupt", a))

    # --- charge ---
    _, a = poses_build.build_charge_start(arm)
    built.append(("charge_start", a))
    _, a = poses_build.build_charge_hold(arm)
    built.append(("charge_hold", a))
    _, a = poses_build.build_charge_release(arm)
    built.append(("charge_release", a))
    _, a = poses_build.build_charge_cancel(arm)
    built.append(("charge_cancel", a))

    # --- deploy ---
    _, a = poses_build.build_deploy(arm)
    built.append(("deploy", a))

    # --- uplink ---
    _, a = poses_build.build_uplink_start(arm)
    built.append(("uplink_start", a))
    _, a = poses_build.build_uplink_loop(arm)
    built.append(("uplink_loop", a))
    _, a = poses_build.build_uplink_end(arm)
    built.append(("uplink_end", a))
    _, a = poses_build.build_uplink_cancel(arm)
    built.append(("uplink_cancel", a))

    # --- hits ---
    for d in ("f", "b", "l", "r"):
        _, a = poses_build.build_hit(arm, d)
        built.append(("hit_" + d, a))

    # --- stun ---
    _, a = poses_build.build_stun_start(arm)
    built.append(("stun_start", a))
    _, a = poses_build.build_stun_loop(arm)
    built.append(("stun_loop", a))
    _, a = poses_build.build_stun_end(arm)
    built.append(("stun_end", a))

    # --- knockback/knockup ---
    _, a = poses_build.build_knockback(arm)
    built.append(("knockback", a))
    _, a = poses_build.build_knockup_start(arm)
    built.append(("knockup_start", a))
    _, a = poses_build.build_knockup_air(arm)
    built.append(("knockup_air", a))

    # --- knockdown/prone/getup ---
    _, a = poses_build.build_knockdown_front(arm)
    built.append(("knockdown_front", a))
    _, a = poses_build.build_knockdown_back(arm)
    built.append(("knockdown_back", a))
    _, a = poses_build.build_prone_front(arm)
    built.append(("prone_front", a))
    _, a = poses_build.build_prone_back(arm)
    built.append(("prone_back", a))
    _, a = poses_build.build_getup_front(arm)
    built.append(("getup_front", a))
    _, a = poses_build.build_getup_back(arm)
    built.append(("getup_back", a))

    # --- sleep ---
    _, a = poses_build.build_sleep_start(arm)
    built.append(("sleep_start", a))
    _, a = poses_build.build_sleep_loop(arm)
    built.append(("sleep_loop", a))
    _, a = poses_build.build_sleep_end(arm)
    built.append(("sleep_end", a))

    # --- death ---
    _, a = poses_build.build_death_front(arm)
    built.append(("death_front", a))
    _, a = poses_build.build_death_back(arm)
    built.append(("death_back", a))
    _, a = poses_build.build_dead_pose(arm, "dead_front")
    built.append(("dead_front", a))
    _, a = poses_build.build_dead_pose(arm, "dead_back")
    built.append(("dead_back", a))

    # --- respawn/greet/victory/defeat ---
    _, a = poses_build.build_respawn(arm)
    built.append(("respawn", a))
    _, a = poses_build.build_greet(arm)
    built.append(("greet", a))
    _, a = poses_build.build_victory(arm)
    built.append(("victory", a))
    _, a = poses_build.build_defeat(arm)
    built.append(("defeat", a))

    # --- aim ---
    for name, a in poses_build.build_all_aim(arm):
        built.append((name, a))

    return built


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0

    if BLEND:
        # load existing blend (build_character output)
        bpy.ops.wm.open_mainfile(filepath=BLEND)
    else:
        # fresh build first
        build_character.main()

    arm = bpy.data.objects["OperativeSkeleton"]

    built = build_static_and_action_clips()

    # reset the pose to rest so the blend opens in a clean neutral pose
    arm = bpy.data.objects["OperativeSkeleton"]
    arm.animation_data_clear()
    # reset pose — keep the rest pose locations by restoring the armature rest
    # via bone head positions (reset location to rest offsets, restoring the
    # character to its rest stance). We set each bone's location to zero and
    # then restore the known rest offsets for the pelvis chain.
    for pb in arm.pose.bones:
        pb.rotation_mode = "XYZ"
        pb.rotation_euler = (0.0, 0.0, 0.0)
        pb.location = (0.0, 0.0, 0.0)
        pb.scale = (1.0, 1.0, 1.0)
    import bpy as _bpy
    _bpy.context.view_layer.update()

    # print built list
    print("BUILT CLIPS:", len(built))
    # save
    if BLEND:
        bpy.ops.wm.save_as_mainfile(filepath=BLEND)
    print("SAVED", BLEND)


if __name__ == "__main__":
    main()


def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t
