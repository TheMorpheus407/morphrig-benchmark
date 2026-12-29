# Animation state contract

The runtime is native C++ (`unreal/Source/MorphRig`). `AOperativeCharacter` owns the states and the clip clock on the game thread. `UOperativeAnimInstance` turns one frame description into a pose on a worker thread. The state names are the animation IDs, plus `idle`, `move` and `viewer`.

## Conventions

* Component space: X = character left, Y = forward, Z = up. The mesh is rotated −90° in the actor, so forward is the actor's +X.
* Aim: yaw + = right, pitch + = up, range −60…+60 and −35…+35 degrees.
* `turn_*` and `pivot_*` contain the turn. The runtime moves it from the pose into the actor with the clip's `yaw_curve`.
* `front` in `hit_f`, `death_front` means the impact came from the front. `knockdown_front` and `prone_front` mean face-down.

## Priorities

A higher number replaces a lower one. Two forced states of the same number do not replace each other until the `recovery` marker.

| Priority | States | Entered by |
|---:|---|---|
| 110 | `respawn` | respawn command, only when dead |
| 100 | `death_front`, `death_back`, `dead_front`, `dead_back` | death, from every living state, once |
| 70 | `knockup_*`, `knockdown_*`, `prone_*`, `getup_*` | forced |
| 58–60 | `stun_*`, `sleep_*` | forced, grounded only |
| 55 | `knockback` | forced |
| 40 | `land_heavy` | impact above 820 cm/s |
| 30–35 | `jump_start`, `jump_air`, `fall`, `dash_*`, `blink_*` | input; cancel actions |
| 20 | melee, casts, channel, charge, uplink, deploy, reload, ranged, `jump_land` | input, landing |
| 10 | `greet`, `victory`, `defeat`, `dialogue` | input; anything may leave them |
| 0 | `idle`, `move`, `start_f`, `stop_f`, `turn_*`, `pivot_*` | locomotion |

`stasis` sits on top: pose, clip clocks, events, face and secondary motion stand still. Hits and commands are rejected, only death and reset pass.

## Movement and interruption rules

| Action | Travel | Leaves early |
|---|---|---|
| `ranged_fire`, `ranged_burst`, `cast_directional` | free, upper-body layer, follows the aim grid | next action after `recovery`; disarm / silence |
| `reload` | walk speed, upper-body layer | interrupt. Before `cell_detach` the old cell stays seated. After it the cell drops, the emitter is empty and firing starts a new reload at frame 20 |
| `melee_1…3` | rooted | next blade input from `combo_window`; travel or action after `recovery` |
| `cast_ground`, `cast_self`, `deploy` | rooted | travel or action after `recovery`; interrupt. The beacon returns to the belt if it was not released yet |
| `channel_*` | rooted, aim stays live | at any frame: interrupt or travel input → `channel_interrupt`; stop → `channel_end` |
| `charge_*` | rooted | at any frame: release → `charge_release`, cancel or interrupt → `charge_cancel` |
| `uplink_*` | rooted | at any frame: travel, hit, cancel or interrupt → `uplink_cancel`. `uplink_end` does not blink by itself |
| `dash_*` | root motion drives the capsule, 200 cm at every playback rate | after `dash_end` |
| `blink_*` | teleport on `blink_teleport` | after `recovery` of `blink_in` |

Refused input is written to the trace with the reason. Input that arrives slightly early is buffered for 0.55 s.

**Status effects:** root blocks travel, jump, dash and blink but not firing. Silence blocks casts, channel, charge, uplink and blink. Disarm blocks blade, ranged and reload. Fear, charm and taunt steer the travel input and use the concern, joy and anger faces.

## No jump on interruption

Every state or layer change starts an inertialised transition: the difference between the last shown pose and the new clip, including its speed, fades out over 0.07–0.38 s. The feet do this in space, so a planted foot stays planted and a foot that has to move lifts slightly. When the body moves on further than the leg can reach, the foot leaves the ground a little early instead of being dragged.

## Sequences of states

* Stun: `stun_start` → `stun_loop` until the effect ends → `stun_end` → `idle`
* Sleep: `sleep_start` → `sleep_loop` → `sleep_end`. A hit wakes the character.
* Knock-up: `knockup_start` (launch on the `launch` marker) → `knockup_air` → ground contact → `knockdown_back` from frame 9 → `prone_back` → `getup_back`
* Knockdown: impact from the front → `knockdown_back` → `getup_back`; impact from behind → `knockdown_front` → `getup_front`
* Death: front half → `death_front` → `dead_front`; rear half → `death_back` → `dead_back`. In the air the body holds before the ground contact frame until it lands. A body that already lies or kneels continues from the matching contact frame of the death clip.
* Respawn: clean props, `respawn` → `idle`.

## Layers in evaluation order

1. Body: state clip or the eight-direction gait mix (shared phase, left contact 0, right contact 0.5, speed-matched).
2. Turn removal for `yaw_curve` clips.
3. Stance overlay: wounded or combat arms above the gait.
4. Aim grid (nine samples, bilinear in component space, residual removed at the shoulder).
5. Upper-body layer, blended in component space from spine to fingers.
6. Inertialised transition.
7. Additive hit on spine, head, arms and part of the pelvis. The feet keep their goals.
8. Ground: height and slope per foot, landing prediction, pelvis, planted-foot lock, leg IK. Lying states align the whole body to the slope instead.
9. Look-at for neck, head and eyes.
10. Helper and twist bones, hair and strap simulation, face, props.

## Markers

Markers are `UOperativeEventNotify` notifies on the imported sequences. The character advances the time and fires a marker when the interval of this frame passes it.
Each playback has its own number. A marker fires once per playback and loop, and never after that playback was replaced. Blending does not sample markers at all, so it cannot duplicate them. The rate (0.5–1.5) only scales time, so it cannot add hits.

| Group | Markers |
|---|---|
| Blade | `blade_extend`, `hit_window_begin`, `hit_window_end`, `combo_window`, `recovery`, `blade_retract` |
| Ranged | `aim_ready`, `muzzle_1`…`muzzle_3`, `recovery` |
| Reload | `cell_grab`, `cell_detach`, `cell_swap`, `cell_insert`, `reload_complete` |
| Casts | `cast_gather`, `cast_release`, `recovery` |
| Channel | `channel_ready`, `channel_begin`, `channel_tick`, `channel_release`, `channel_break` |
| Charge | `charge_begin`, `charge_full`, `charge_pulse`, `charge_release`, `charge_vent` |
| Uplink | `uplink_open`, `uplink_ready`, `uplink_tap`, `uplink_confirm`, `uplink_complete`, `uplink_break` |
| Deploy | `beacon_grab`, `beacon_attach`, `beacon_contact`, `beacon_release` |
| Travel | `foot_contact_l/r`, `foot_off_l/r`, `takeoff`, `land`, `dash_begin`, `dash_end`, `blink_teleport` |
| Reactions | `hit_peak`, `stun_impact`, `launch`, `impact`, `body_contact`, `hand_contact_l/r`, `knee_contact_l/r`, `prone`, `death`, `dead` |

A hit window that is left early is closed immediately. One target can be struck once per window.

The exact frames are in `animation_manifest.json`.

## Using the character in another game

`AOperativeCharacter` has no input code. Drive it with `SetMove`, `SetGait`, `SetFacing`, `SetAim`, `SetAimPoint`, `Do(name)`, `Dash`, `Hit`, `Apply(effect)`, `Kill`, `Respawn`, all callable from Blueprint, and listen to `OnEvent`. Hit detection, damage and authority belong to the game.
