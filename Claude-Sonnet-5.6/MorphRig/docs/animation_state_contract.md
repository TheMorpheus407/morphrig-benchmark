# Animation state contract

Runtime: a native animation controller (`unreal/Source/MorphRig/MorphAnimInstance.cpp`) driven by the state
machine in `MorphCharacter.cpp`. No Animation Blueprint graph is used. All times are clip seconds at rate 1.0.

## Pose layers, in evaluation order

1. **Base**: the locomotion blend (idle or 8-way walk/run/sprint), or the clip of the active status.
2. **Upper body override** (`spine_01` and above): upper-body actions (ranged, reload, directional cast, charge).
3. **Full body override**: full-body actions and transitions.
4. **Aim layer** (upper body): bilinear blend of the 3 x 3 `aim_*` poses. While aiming with no arm action the upper
   body takes that pose (the lower spine in mesh space, so a moving pelvis does not swing the aim). During channel,
   charge, directional cast and hip-fired shots, whose clips raise the arm themselves, only the offset from
   `aim_level_center` is added. A shot fired while already aiming keeps the aim pose and adds the clip's recoil
   from the muzzle marker on.
5. **Additive hit reactions** (`hit_*`, up to three at once).
6. Root bone held at the reference pose (root motion drives the capsule, never the mesh).
7. **Cross-fade** from the last displayed pose after every state change (0.05 to 0.3 s; upper body only for
   upper-body actions). Nothing ever jumps to a clip's first frame.
8. Procedural: foot IK and foot lock, pelvis adjustment, knee/hip half bones, look-at, eyes, jaw, ponytail.

Facial morph curves are evaluated from the active clip and applied with the panel overrides.

## States and priorities

A character is in exactly one of: a **status** (overrides everything), an **action** (on top of locomotion), or
plain locomotion. Two full-body states can never drive the same bones at once.

### Status priority (highest first)

| Priority | Status | Clips | Ends | Rules |
|---|---|---|---|---|
| 9 | death | `death_front/back` -> `dead_front/back` | only by respawn | Cancels every action and status, happens once (further deaths ignored). Hit from the front uses `death_front`. |
| 8 | respawn | `respawn` | after the clip | Only from death. Restores props (ammo 6, beacon on the belt), clears all restrictions. |
| 7 | knock-up | `knockup_start` -> `knockup_air` -> `land_heavy` | on landing + clip | `forced_launch` marker launches the capsule (640 cm/s). |
| 6 | knockdown | `knockdown_back` -> `prone_back` (1.6 s) -> `getup_back`, or the `front` set | after get-up | Hit from the front falls onto the back (`_back`), from behind onto the face (`_front`). |
| 5 | knockback | `knockback` | after the clip | The capsule is driven backwards with the clip's speed curve (about 74 cm in 0.57 s). |
| 4 | sleep | `sleep_start` -> `sleep_loop` (6 s) -> `sleep_end` | timer or damage | Any hit wakes the sleeper. |
| 3 | stun | `stun_start` -> `stun_loop` (2.4 s) -> `stun_end` | timer | |
| 2 | blink | `blink_out` -> `blink_in` | after the clips | The `blink_teleport` marker moves the actor 400 cm along the input (swept). No travel is baked. |
| 1 | dash | `dash_f/b/l/r` | after the clip | 2 m root motion drives the capsule (swept, slides up walkable slopes). |

A request replaces the current status only if its priority is equal or higher; weaker requests are ignored and
logged. Any status cancels the running action (a channel reports *interrupted*, an uplink *cancelled*).

### Actions

Action priority: jump 40; melee, reload, casts, channel, charge, deploy, uplink 30; ranged 25; social and
dialogue 10; browser preview 6; start/stop/turn/pivot transitions 5. A request replaces a lower one. After the
`recovery` marker of the running action, another action of priority 25 or more may follow immediately.

| Action | Body | Movement | Sustain, finish, interrupt |
|---|---|---|---|
| melee | full | locked | `melee_1` -> `_2` -> `_3`: pressing again queues the next swing at `recovery`. Hit window between `hit_start` and `hit_end`. |
| ranged shot / burst | upper | free | Muzzle markers 1 / 3; ammo 6. |
| reload | upper | walk speed | `cell_out`, `cell_in` (ammo restored), `cell_seated`. |
| directional cast | upper | free | `cast_release`. |
| ground / self cast | full | locked | `cast_release`. |
| channel | full | locked | `channel_start` -> `channel_loop` until pressed again -> `channel_end`. A release during the start is buffered. **Interrupt** (`channel_interrupt`): interrupt key, a new move order (or one held for more than 0.35 s), or any status. Movement resumes 0.2 s into the interrupt clip. |
| charge | upper | walk speed | `charge_start` -> `charge_hold`. Press again at any time to release (`charge_release`; an early press is honoured after 0.2 s). Interrupt key: `charge_cancel`, nothing is released. |
| deploy | full | locked | `beacon_grab`, `beacon_release` (the beacon leaves the belt and stands on the ground; recalled after 25 s, on reset, respawn or a new deploy). |
| uplink | full | locked | `uplink_start` -> `uplink_loop` (3.2 s) -> `uplink_end`. Cancel (`uplink_cancel`): key, move order, taking a hit, or any status. |
| jump | full | air control | `jump_start` (`takeoff` launches) -> `jump_air` -> `fall` after 0.85 s -> `jump_land`, or `land_heavy` above 820 cm/s impact speed. Walking off a ledge enters `fall`. |
| greet, victory, defeat, dialogue | full | a move order ends it | Dialogue starts the audio at `audio_start` and stops it when interrupted. |
| `start_f`, `stop_f` | full | capsule follows the clip's speed curve | Starting forward into run or sprint, releasing while running forward. `start_f` ends if input stops, `stop_f` if input resumes. |
| `turn_l90/r90` | full | standing | Facing changes by more than 70 degrees while standing. |
| `pivot_l180/r180` | full | capsule follows the clip | Reversal of more than 150 degrees above 250 cm/s. |
| preview (browser) | full | locked | Plays any clip as is. Markers that would move the actor are suppressed. |

### Restrictions

| Flag | Blocks | Still allowed |
|---|---|---|
| rooted | travel, jump, dash, blink | upper-body and stationary actions, facing |
| silenced | casts, channel, charge, uplink, blink | melee, ranged, movement, dash |
| disarmed | melee, ranged, reload | casts, movement |
| stasis | everything except death; time is frozen and the current pose is held | |
| feared | actions, dash, blink | runs away from the source with the normal run clips |
| charmed | actions, dash, blink | walks to the source, then watches it |
| taunted | dash, blink | runs to the source and swings (`melee_1`) |

## Locomotion, facing and aim

* Speeds: walk 150, run 400, sprint 650 cm/s. Sprint only within about 30 degrees of the facing direction. The
  wounded idle caps speed at 150; reload and charge cap it at 150.
* The eight directions are blended from the velocity relative to the facing. Phase is shared, so feet stay in
  step while blending; walk and run blend between 170 and 380 cm/s, run and sprint between 420 and 600. Playback
  rate = speed / nominal clip speed, limited to 0.35..1.8.
* **Free movement** turns the body toward the travel direction (540 deg/s, with a pivot clip for reversals).
  **Strafe / aim** holds the facing (toward the cursor) and uses all eight directions.
* Aim: yaw -60..60 degrees (**+ = the character's right**), pitch -35..35 (**+ = up**), applied to the upper body
  only, so planted legs never rotate. Fades in and out at about 0.1 s. In the self-test the emitter points within
  1.2 degrees of the requested direction, standing and strafing. Look-at adds neck, head and eyes when not fully
  aiming; the eyelids follow the eyes.
* Ground adaptation: three traces under each foot (heel, ball, toe), pelvis lowered to the lower foot, feet
  tilted to the ground (at most 25 degrees), planted feet locked while the clip marks contact, and the mesh
  follows capsule step-ups smoothly. Active only in plain locomotion and actions on the ground.

## Event markers

Markers are fired by the state machine from the clip library, from the clip time of each playback instance:
every marker fires **exactly once per instance** (loops: once per cycle). Blending, interrupting or changing the
rate neither duplicates nor invents them: an interrupted melee that has not reached `hit_start` never opens its
window. Locomotion foot contacts are reported from the shared phase. The same markers are stored on the imported
sequences as `MorphAnimNotify` notifies for editor inspection. The HUD draws them on a timeline with the playhead.

Action rate 0.5x to 1.5x applies to actions, statuses and hits (the locomotion rate follows the speed). The
speech audio is pitched with the rate, so lips stay in sync.

| Marker | Clip and time (s) | Runtime effect |
|---|---|---|
| `asleep` | sleep_start 2.40 | log and timeline only |
| `audio_start` | dialogue 0.00 | speech audio starts |
| `awake` | sleep_end 0.33 | log and timeline only |
| `beacon_grab` | deploy 0.43 | hand takes the beacon |
| `beacon_release` | deploy 0.97 | beacon stands on the ground |
| `blink_appear` | blink_in 0.00 | log and timeline only |
| `blink_settle` | blink_in 0.17 | log and timeline only |
| `blink_teleport` | blink_out 0.30 | actor teleported |
| `body_impact` | land_heavy 0.30, melee_3 0.50, knockdown_front 0.37, knockdown_front 0.77, knockdown_back 0.40, knockdown_back 0.77, sleep_start 1.47, death_front 1.13, death_front 1.40, death_back 0.77, death_back 1.43 | log and timeline only |
| `cast_release` | cast_directional 0.37, cast_ground 0.67, cast_self 0.57 | projectile or rings |
| `celebrate` | victory 0.63 | log and timeline only |
| `cell_in` | reload 1.63 | cell inserted, ammo restored |
| `cell_out` | reload 0.63 | cell leaves the emitter |
| `cell_seated` | reload 1.83 | cell locked |
| `channel_begin` | channel_start 0.40 | beam on |
| `channel_interrupted` | channel_interrupt 0.00 | beam off, red flash |
| `channel_release` | channel_end 0.13 | beam off |
| `charge_begin` | charge_start 0.20 | orb grows |
| `charge_cancelled` | charge_cancel 0.03 | orb removed |
| `charge_ready` | charge_start 0.70 | full charge |
| `charge_release` | charge_release 0.30 | orb fired |
| `control_regained` | stun_end 0.57, getup_front 1.67, getup_back 1.73, sleep_end 2.33, respawn 2.80 | log and timeline only |
| `dash_start` | dash_f 0.10, dash_b 0.10, dash_l 0.10, dash_r 0.10 | log and timeline only |
| `dead` | death_front 2.00, death_back 2.00 | log and timeline only |
| `defeat_visible` | defeat 0.53 | log and timeline only |
| `eyes_open` | respawn 0.93 | log and timeline only |
| `foot_l` | walk_f 0.00, walk_fl 0.00, walk_l 0.00, walk_bl 0.00, walk_b 0.00, walk_br 0.00, walk_r 0.00, walk_fr 0.00, run_f 0.00, run_fl 0.00, run_l 0.00, run_bl 0.00, run_b 0.00, run_br 0.00, run_r 0.00, run_fr 0.00, sprint_f 0.00, start_f 0.27, stop_f 0.23, turn_l90 0.37, turn_r90 0.60, pivot_l180 0.50, pivot_r180 0.27, melee_3 0.47, knockback 0.30, getup_front 1.03, death_back 0.43 | left foot contact |
| `foot_r` | walk_f 0.47, walk_fl 0.43, walk_l 0.37, walk_bl 0.40, walk_b 0.43, walk_br 0.40, walk_r 0.37, walk_fr 0.43, run_f 0.33, run_fl 0.33, run_l 0.30, run_bl 0.30, run_b 0.33, run_br 0.30, run_r 0.30, run_fr 0.33, sprint_f 0.27, start_f 0.63, stop_f 0.47, turn_l90 0.60, turn_r90 0.37, pivot_l180 0.27, pivot_r180 0.50, knockback 0.17, knockback 0.50, death_front 0.47 | right foot contact |
| `forced_launch` | knockup_start 0.03 | capsule launched |
| `greet_visible` | greet 0.40 | log and timeline only |
| `hit_end` | melee_1 0.47, melee_2 0.47, melee_3 0.57 | melee window closes |
| `hit_impact` | hit_f 0.03, hit_b 0.03, hit_l 0.03, hit_r 0.03, knockdown_front 0.03, knockdown_back 0.03, death_front 0.03, death_back 0.03 | log and timeline only |
| `hit_start` | melee_1 0.33, melee_2 0.33, melee_3 0.43 | melee window opens (blade trail, target test) |
| `knockback_begin` | knockback 0.03 | log and timeline only |
| `land` | jump_land 0.10, land_heavy 0.10, dash_f 0.33, dash_b 0.33, dash_l 0.33, dash_r 0.33 | log and timeline only |
| `line_alarm` | dialogue 7.60 | log and timeline only |
| `line_command` | dialogue 0.47 | log and timeline only |
| `line_concern` | dialogue 4.87 | log and timeline only |
| `line_confident` | dialogue 2.37 | log and timeline only |
| `line_determined` | dialogue 12.07 | log and timeline only |
| `line_resolve` | dialogue 9.07 | log and timeline only |
| `muzzle` | ranged_fire 0.10, ranged_burst 0.13, ranged_burst 0.23, ranged_burst 0.33 | tracer and flash from the emitter, one round used |
| `push_off` | getup_front 0.67, getup_back 1.07 | log and timeline only |
| `reconstruct_pulse` | respawn 0.27 | log and timeline only |
| `recovery` | melee_1 0.57, melee_2 0.57, melee_3 0.77, ranged_fire 0.23, ranged_burst 0.50, reload 1.90, cast_directional 0.57, cast_ground 0.90, cast_self 0.83, charge_release 0.50, deploy 1.27 | another action may follow |
| `respawn_begin` | respawn 0.00 | log and timeline only |
| `sit_up` | getup_back 0.67 | log and timeline only |
| `stun_begin` | stun_start 0.07 | log and timeline only |
| `takeoff` | jump_start 0.37 | capsule launched |
| `uplink_begin` | uplink_start 0.63 | log and timeline only |
| `uplink_cancelled` | uplink_cancel 0.03 | log and timeline only |
| `uplink_complete` | uplink_end 0.17 | completion ring |

Entry and exit states, layer, root motion policy and contact spans of every clip: `animation_manifest.json`.
