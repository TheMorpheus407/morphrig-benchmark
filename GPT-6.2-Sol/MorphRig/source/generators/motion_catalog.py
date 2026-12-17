"""Inventory, timing and the action-level event contract for the Operative."""
import csv
import json
from pathlib import Path

SAMPLE_RATE = 30
FBX_TAKE_NAME = 'TESSERA / Operative 07'
DIRECTIONS = ('f', 'fl', 'l', 'bl', 'b', 'br', 'r', 'fr')
DURATIONS = {
    'idle_relaxed': 108, 'idle_combat': 90, 'idle_wounded': 113, 'sprint_f': 18,
    'start_f': 16, 'stop_f': 17, 'turn_l90': 21, 'turn_r90': 21,
    'pivot_l180': 25, 'pivot_r180': 25, 'jump_start': 12, 'jump_air': 22,
    'jump_land': 16, 'fall': 24, 'land_heavy': 25,
    'dash_f': 15, 'dash_b': 16, 'dash_l': 14, 'dash_r': 14,
    'blink_out': 9, 'blink_in': 12,
    'melee_1': 22, 'melee_2': 24, 'melee_3': 32,
    'ranged_fire': 11, 'ranged_burst': 20, 'reload': 62,
    'cast_directional': 22, 'cast_ground': 32, 'cast_self': 24,
    'channel_start': 17, 'channel_loop': 36, 'channel_end': 15, 'channel_interrupt': 12,
    'charge_start': 21, 'charge_hold': 31, 'charge_release': 22, 'charge_cancel': 15,
    'deploy': 46, 'uplink_start': 23, 'uplink_loop': 48, 'uplink_end': 18, 'uplink_cancel': 16,
    'hit_f': 11, 'hit_b': 10, 'hit_l': 12, 'hit_r': 11,
    'stun_start': 24, 'stun_loop': 45, 'stun_end': 24, 'knockback': 23,
    'knockup_start': 18, 'knockup_air': 26, 'knockdown_front': 37, 'knockdown_back': 40,
    'prone_front': 65, 'prone_back': 68, 'getup_front': 63, 'getup_back': 68,
    'sleep_start': 43, 'sleep_loop': 82, 'sleep_end': 42,
    'death_front': 65, 'death_back': 72, 'respawn': 58,
    'greet': 58, 'victory': 83, 'defeat': 65, 'dialogue': 450,
}
DURATIONS.update({f'walk_{direction}': 30 for direction in DIRECTIONS})
DURATIONS.update({f'run_{direction}': 22 for direction in DIRECTIONS})
EVENTS = {
    'start_f': [('toe_off_R', .33), ('foot_L', .78)],
    'stop_f': [('foot_L', .31), ('foot_R', .71)],
    'turn_l90': [('turn_start', 0), ('foot_R', .47), ('foot_L', .86), ('turn_end', 1)],
    'turn_r90': [('turn_start', 0), ('foot_L', .47), ('foot_R', .86), ('turn_end', 1)],
    'pivot_l180': [('turn_start', 0), ('foot_R', .47), ('foot_L', .86), ('turn_end', 1)],
    'pivot_r180': [('turn_start', 0), ('foot_L', .47), ('foot_R', .86), ('turn_end', 1)],
    'jump_start': [('takeoff', .74)],
    'jump_land': [('foot_L', 0), ('foot_R', .14), ('landing_recovered', 1)],
    'land_heavy': [('foot_L', 0), ('foot_R', .14), ('landing_recovered', 1)],
    'blink_out': [('blink_teleport', .89)],
    'blink_in': [('foot_L', .23), ('foot_R', .35)],
    'melee_1': [('blade_extend', .18), ('melee_hit_open', .36), ('melee_hit_close', .55), ('melee_recovery', .72), ('blade_retract', .9)],
    'melee_2': [('blade_extend', .15), ('melee_hit_open', .34), ('melee_hit_close', .55), ('melee_recovery', .69), ('blade_retract', .92)],
    'melee_3': [('blade_extend', .24), ('melee_hit_open', .45), ('melee_hit_close', .62), ('melee_recovery', .76), ('blade_retract', .95)],
    'ranged_fire': [('muzzle_fire', .28)],
    'ranged_burst': [('muzzle_fire', .20), ('muzzle_fire', .43), ('muzzle_fire', .66)],
    'reload': [('reload_unlatch', .20), ('reload_handoff_left', .32), ('reload_handoff_emitter', .74), ('reload_latched', .85)],
    'cast_directional': [('cast_release', .46)],
    'cast_ground': [('cast_release', .63)],
    'cast_self': [('cast_release', .52)],
    'channel_start': [('channel_active', 1)],
    'channel_end': [('channel_release', .28)],
    'channel_interrupt': [('channel_cut', 0)],
    'charge_start': [('charge_ready', 1)],
    'charge_release': [('charge_release', .35)],
    'charge_cancel': [('charge_cancel', 0)],
    'deploy': [('deploy_attach_hand', .23), ('deploy_release', .60)],
    'uplink_start': [('uplink_active', 1)],
    'uplink_end': [('uplink_complete', .61)],
    'uplink_cancel': [('uplink_cancel', 0)],
    'knockback': [('forced_travel_begin', 0), ('foot_L', .35), ('foot_R', .68), ('forced_travel_end', .9)],
    'knockup_start': [('forced_launch', .28)],
    'knockdown_front': [('floor_hands', .63), ('floor_body', .83)],
    'knockdown_back': [('floor_hip', .70), ('floor_body', .87)],
    'getup_front': [('floor_hands', .22), ('foot_R', .53), ('foot_L', .83)],
    'getup_back': [('floor_hand_R', .33), ('foot_L', .52), ('foot_R', .83)],
    'sleep_start': [('sleep_sustain', 1)],
    'death_front': [('floor_body', .66), ('terminal_pose', 1)],
    'death_back': [('floor_body', .72), ('terminal_pose', 1)],
    'respawn': [('respawn_visible', .10), ('respawn_ready', 1)],
    'dialogue': [('dialogue_audio', 0)],
}
for direction in DIRECTIONS:
    for mode, stance in (('walk', .6), ('run', .36)):
        EVENTS[f'{mode}_{direction}'] = [
            ('foot_L', 0), ('toe_off_R', (.5 + stance) % 1),
            ('foot_R', .5), ('toe_off_L', stance)
        ]
EVENTS['sprint_f'] = [('foot_L', 0), ('toe_off_L', .30), ('foot_R', .5), ('toe_off_R', .8)]
for direction in ('f', 'b', 'l', 'r'):
    EVENTS[f'dash_{direction}'] = [('dash_launch', .13), ('dash_brake', .74), ('foot_L', .87), ('foot_R', .94)]
TRANSITIONS = {
    'start_f': ('locomotion', 'locomotion'), 'stop_f': ('locomotion', 'idle'),
    'jump_start': ('grounded', 'jump_air'), 'jump_air': ('jump_start', 'jump_land'),
    'fall': ('airborne', 'land_heavy'), 'jump_land': ('airborne', 'locomotion'),
    'land_heavy': ('airborne', 'locomotion'), 'blink_out': ('grounded', 'blink_in'),
    'blink_in': ('blink_out', 'locomotion'), 'channel_start': ('grounded', 'channel_loop'),
    'channel_loop': ('channel_start', 'channel_end|channel_interrupt'),
    'channel_end': ('channel_start|channel_loop', 'locomotion'),
    'channel_interrupt': ('channel_start|channel_loop', 'locomotion'),
    'charge_start': ('grounded', 'charge_hold'), 'charge_hold': ('charge_start', 'charge_release|charge_cancel'),
    'charge_release': ('charge_start|charge_hold', 'locomotion'),
    'charge_cancel': ('charge_start|charge_hold', 'locomotion'),
    'uplink_start': ('grounded', 'uplink_loop'), 'uplink_loop': ('uplink_start', 'uplink_end|uplink_cancel'),
    'uplink_end': ('uplink_start|uplink_loop', 'locomotion'),
    'uplink_cancel': ('uplink_start|uplink_loop', 'locomotion'),
    'stun_start': ('alive', 'stun_loop'), 'stun_loop': ('stun_start', 'stun_end'),
    'stun_end': ('stun_loop', 'locomotion'), 'knockup_start': ('alive', 'knockup_air'),
    'knockup_air': ('knockup_start', 'knockdown_back|knockdown_front'),
    'knockdown_front': ('alive', 'prone_front'), 'knockdown_back': ('alive', 'prone_back'),
    'prone_front': ('knockdown_front', 'getup_front'), 'prone_back': ('knockdown_back', 'getup_back'),
    'getup_front': ('prone_front', 'locomotion'), 'getup_back': ('prone_back', 'locomotion'),
    'sleep_start': ('alive', 'sleep_loop'), 'sleep_loop': ('sleep_start', 'sleep_end'),
    'sleep_end': ('sleep_loop', 'locomotion'), 'death_front': ('alive', 'dead_front'),
    'death_back': ('alive', 'dead_back'), 'dead_front': ('death_front', 'respawn'),
    'dead_back': ('death_back', 'respawn'), 'respawn': ('dead_front|dead_back', 'locomotion'),
}


def read_alignment(project):
    path = project / 'source/audio/dialogue_alignment.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


def animation_entries(project):
    alignment = read_alignment(project)
    inventory = Path(__file__).with_name('inventory.csv')
    with inventory.open(newline='', encoding='utf-8') as handle:
        rows = list(csv.DictReader(handle))

    entries = []
    for row in rows:
        clip = row['id']
        form = row['form']
        duration_frames = 0 if form == 'pose' else DURATIONS[clip]
        if clip == 'dialogue' and alignment:
            duration_frames = round(float(alignment['duration_seconds']) * SAMPLE_RATE)
        layer = 'full_body'
        if clip.startswith('aim_') or clip in ('ranged_fire', 'ranged_burst', 'cast_directional'):
            layer = 'upper_body'
        if form == 'additive':
            layer = 'upper_body_additive'
        entry, exit = TRANSITIONS.get(clip, ('locomotion', 'locomotion'))
        if clip.startswith(('idle_', 'walk_', 'run_', 'sprint_')):
            entry = 'grounded'
        if clip.startswith('aim_'):
            entry = exit = 'aim_layer'
        nominal_speed = 0
        if clip.startswith('walk_'):
            nominal_speed = 150
        elif clip.startswith('run_'):
            nominal_speed = 400
        elif clip == 'sprint_f':
            nominal_speed = 650
        elif row['root_movement'] == 'root_motion':
            nominal_speed = round(200 * SAMPLE_RATE / duration_frames, 3)

        event_markers = []
        for name, position in sorted(EVENTS.get(clip, []), key=lambda pair: pair[1]):
            frame = round(position * duration_frames)
            event_markers.append({'name': name, 'frame': frame + 1, 'time_seconds': frame / SAMPLE_RATE})
        entries.append({
            'id': clip, 'form': form, 'source_action': clip, 'baked_action': f'BAKED_{clip}',
            'export_file': f'export/animations/{clip}.fbx', 'export_take': FBX_TAKE_NAME,
            'export_frame_count': max(2, 1 + duration_frames),
            'unreal_asset': f'/Game/Operative/Animations/{clip}.{clip}',
            'frame_start': 1, 'frame_end': 1 + duration_frames, 'frame_count': 1 + duration_frames,
            'sample_rate': SAMPLE_RATE, 'duration_seconds': duration_frames / SAMPLE_RATE,
            'loop': form == 'loop', 'root_motion_policy': row['root_movement'],
            'nominal_speed_cm_s': nominal_speed, 'intended_layer': layer,
            'event_markers': event_markers, 'entry_state': entry, 'exit_state': exit,
            'required_behavior': row['required_behavior'],
        })
    return entries


def write_manifest(project, entries=None):
    entries = entries or animation_entries(project)
    manifest = {
        'schema_version': 1, 'sample_rate': SAMPLE_RATE,
        'frame_convention': 'Inclusive 1-based Blender frames. Time zero is frame 1. Poses are held single authored frames.',
        'axes': {'source_up': '+Z', 'source_forward': '-Y', 'source_left': '+X'},
        'aim_grid': {'yaw_degrees': [-60, 0, 60], 'pitch_degrees': [-35, 0, 35],
                     'signs': 'Positive yaw points to the operative’s left. Positive pitch points up.'},
        'animations': entries,
    }
    path = project / 'docs/animation_manifest.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return entries


if __name__ == '__main__':
    write_manifest(Path(__file__).resolve().parents[2])
