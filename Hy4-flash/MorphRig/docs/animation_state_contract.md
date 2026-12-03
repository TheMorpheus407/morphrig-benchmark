# Animation state contract

All 96 required IDs are listed in `docs/animation_manifest.json` with exact
frame ranges, event markers, loop flags, layers, root-motion policy and
entry/exit states. Source FPS is 30; Unreal playback uses the same rate with
0.5×–1.5× action-rate support.

## State groups and priority

1. **Death** (`death_front/back`, `dead_front/back`) — terminal; overrides all
   nonterminal actions, fires `impact` then `settle`; `dead_*` is the exact held
   final pose of the matching death clip. Only `respawn` exits this state.
2. **Recovery / prone** — `knockdown_front/back` → `prone_front/back` →
   `getup_front/back`; front/back variants are selected by the incoming hit
   direction, not mirrored duplicates. `getup_front` and `getup_back` return to
   `idle_combat`.
3. **Disable** — `stun_start` → `stun_loop` → `stun_end`, `sleep_start` →
   `sleep_loop` → `sleep_end`, `knockup_start` → `knockup_air` → landing.
   These are alive states with breathing and no sliding.
4. **Locomotion** — `idle_*`, eight-direction `walk_*`/`run_*`, `sprint_f`,
   `start_f`, `stop_f`, `turn_*`, `pivot_*`, jump/fall/landing and dashes.
   Locomotion is body-relative and blends with an independently controlled
   facing/aim layer; nominal speeds are 150/400/650 cm/s for walk/run/sprint.
5. **Actions** — melee, ranged, casts, channel, charge, deploy, uplink,
   social and dialogue. Upper-body actions (`ranged_fire`, `ranged_burst`,
   `aim_*`) are authored as upper-body layers; the full-body actions document
   their movement/interruption rules below.

A request from a lower-priority group is ignored while a higher-priority
full-body state is active; additive `hit_*` is the exception and may layer at
any time without moving planted feet.

## Interruptible states

* `channel_start` → `channel_loop` (repeatable) → `channel_end` or
  `channel_interrupt`. Interruption starts from the current pose and never
  teleports to the first frame. The packaged client exposes `V` /
  `morph.channelstop` to interrupt midway.
* `charge_start` → `charge_hold` (repeatable) → `charge_release` or
  `charge_cancel`; release timing is caller-controlled.
* `uplink_start` → `uplink_loop` → `uplink_end` or `uplink_cancel`.
* `blink_out` fires a `teleport_event`; the actor destination is an external
  event, never baked translation. `blink_in` plants and settles.

## Layering and aim

The nine aim poses are a reusable upper-body layer on a yaw grid of −60/0/+60°
and pitch grid of −35/0/+35° (negative pitch = down, positive yaw = left).
They key only the upper body so planted legs are not rotated through the floor.
`ranged_fire` and `ranged_burst` are upper-body layers and can play while the
locomotion state continues. `hit_*` actions are additive by contract.

In the packaged showcase, single-node playback selects one full-body action
at a time with an instantaneous state change; combined upper-body/lower-body
situations are covered by dedicated full-body authored clips (aim poses,
moving attack poses) rather than a runtime multi-node blend. See
`docs/known_issues.md`.

## Event markers

Manifest events include: foot contacts on every locomotion loop; `takeoff`,
`land`, `impact`; dash start/end; `hit_window` and `recovery` per melee;
three separate `muzzle` markers for `ranged_burst`; `cell_release` /
`cell_seat`; `cast_release`; channel and charge transitions; `beacon_release`;
uplink success/cancel; hit impact; teleport; death settle; respawn activate.
Markers are authored at exact frames in the manifest; the showcase prints a
state/event trace through `MORPH_TRACE` and writes it to
`build/Linux/performance/morph_demo_trace.txt`.

## Root motion, rate and transition rules

`dash_f/b/l/r` contain 2 m of root translation and are capsule-driven; all
other entries are in-place. Root prevents translation but does not suppress
eligible upper-body actions. Action rate is clamped to 0.5×–1.5×; animations
are authored so contacts remain coherent across that range. Death during a
cast or jump resolves to the death state with the appropriate front/back
variant; a hit while moving layers additively and does not snap planted feet.

## Showcase state machine

`AMorphShowcasePawn` implements state selection, event logging, the 25-step
deterministic sequence (`morph.demo`), camera modes, LOD/team/instance toggles,
facial control console commands and warmed-up frame-time logging. The demo
prints `MORPH_DEMO_START`, one `MORPH_TRACE` line per step and `MORPH_DEMO_DONE`.
