# MORPHRIG Operative — Animation State & Layering Contract

This document describes the animation controller implemented by the native Unreal module
`MorphRig` (`Source/MorphRig/OperativeAnimInstance.*`, `OperativeShowcase.*`,
`MorphRigPlayerController.*`, `MorphRigHUD.*`). It is the runtime contract behind the 96 delivered
assets; every referenced clip ID matches `required_animations.csv` and `docs/animation_manifest.json`.

## 1. Animation evaluator and layers

`UOperativeAnimInstance` + `FOperativeAnimInstanceProxy` evaluate a deterministic stack of sampled
`UAnimSequence` assets on the single skeletal mesh (8 material slots, 3 LODs, 39 morph targets):

| Layer | Blend | Source assets | Purpose |
|---|---|---|---|
| **Base** | PlayBase crossfade 0.08–0.14 s | idle / 8-dir walk / 8-dir run / sprint / full-body actions / states | Full-body pose, root motion, event markers |
| **Aim overlay** | Weighted upper-body mask, 0.15–0.18 s | 9 `aim_<pitch>_<yaw>` poses | Pitch/yaw aim layer, never rotates planted legs through the floor |
| **Hit additive** | One-shot additive, 0.32 s | `hit_f`, `hit_b`, `hit_l`, `hit_r` | Directional hit reaction on top of idle/motion; feet stay planted |
| **Action overlay** | Weighted upper-body mask, 0.05–0.12 s | ranged/reload/cast_directional/cast_self/channel/charge/uplink/upper-body clips | Actions while moving; still fires own markers |

Faces are evaluated separately per frame in `AOperativeShowcase::UpdateFaceMorphs`:
`GFaceClipTracks` (generated from `docs/face_animation_curves.json` into `OperativeData.h`) sample
the active clip's face curves at the clip time; manual face-panel controls (presets, L/R blink,
viseme hold) and the `HitFaceTimer` pain/impact override are blended on top. Unreal morph targets
are only updated when a value changes by > 0.002 (cached in `LastMorphValues`).

Root motion (`dash_f/b/l/r`) is handled by the showcase actor, not by moving the mesh component:
`TriggerDash` starts the clip (full-body lock) and integrates the 2 m displacement into the actor
location in proportion to clip time, so the capsule always tracks the mesh. All other clips are
in-place; `UpdateMovement` translates the actor at 150/400/650 cm/s (walk/run/sprint) with the gait
direction chosen from the input in the actor's facing frame.

## 2. States and priority

`AOperativeShowcase::EMode`: `Normal`, `Stun`, `Prone`, `Dead`, `Channel`, `Charge`, `Uplink`,
`Dialogue`, `Sleep`, `Knockup`.

Priority (highest wins; lower-priority requests are rejected or queued as described):

1. **`Dead`** — entered by `DeathFront`/`DeathBack` (`death_front` / `death_back` one-shot →
   `dead_front` / `dead_back` held pose). `TriggerDeath` returns immediately if already `Dead`: death
   occurs once and overrides any non-terminal state (stun, prone, channel, charge, uplink, dialogue,
   jump, dash, cast, reload, overlay actions). While dead, all other action triggers are ignored
   except `TriggerRespawn` / `ResetAll`.
2. **`Respawn`** — `respawn` one-shot (available from dead or live), full-body lock; on completion
   returns to `Normal` with `idle_combat` (restores a valid living state; skinned props never detach).
3. **`Dialogue` / `Sleep` / `Knockup` / `Prone`** — full-body locked states.
   * `Dialogue` = `dialogue` one-shot (`Mode=Dialogue`), starts the WAV via `StartDialogueAudio`;
     any non-death action trigger stops the audio and leaves the mode cleanly.
   * `Sleep` = `sleep_start` → `sleep_loop` (loop) → `sleep_end` (toggle via `F6` / browser).
   * `Knockup` = `knockup_start` → `knockup_air` (loop 0.75 s) → `knockdown_back` → `prone_back`
     (forced-launch, distinct from voluntary jump).
   * `Prone` = `knockdown_front/back` → `prone_front/back` loop → `getup_front/back` → `Normal`.
4. **`Stun`** — `stun_start` → `stun_loop` loop → `stun_end` toggle. Can be interrupted by death
   or knockdown.
5. **`Channel` / `Charge` / `Uplink`** — upper-body overlay state machines with start, loop and
   terminal clips; body can still move only if `bActionLockMove` is false (in the showcase these
   lock movement so the wrist/console contact stays readable). Entry is rejected in `Dead`.
6. **Normal full-body actions** — one-shot clips with `bActionLockMove = true` (melee, deploy,
   cast_ground, jump, dash, blink, getup), or plain clip playback from the browser.
7. **Locomotion / idle / aim** — continuously selected when `Mode == Normal` and no full-body action
   lock is active: `walk_<dir>` / `run_<dir>` / `sprint_f` while moving, else `idle_relaxed` /
   `idle_combat` / `idle_wounded`; aim layer active on top when allowed.

### Transition table (input → clips → exit)

| Trigger | Input | Entry clip sequence | Exit / interrupt |
|---|---|---|---|
| Move (WASD) | hold | `walk_f/fl/l/bl/b/br/r/fr` (Shift = `run_*`, Ctrl = `sprint_f`) | release → idle; facing independent via Q/E |
| Aim | `V`, arrows | `aim_<down/level/up>_<left/center/right>` overlay | toggle off / death / action lock |
| Jump | Space | `jump_start` → `jump_air` loop (0.34 s) → `jump_land` | auto-return to locomotion; blocked while dead/non-normal |
| Dash | Alt+W/A/S/D | `dash_f/b/l/r` (root motion 2 m) | auto-return; root-motion integrates capsule/actor |
| Blink | F5 | `blink_out` (teleport event at marker once) → `blink_in` | auto-return at destination +3.2 m |
| Melee | H / J / K | `melee_1` / `melee_2` / `melee_3` (full body) | auto-return; hit windows in markers |
| Ranged | F / G | `ranged_fire` / `ranged_burst` (upper-body overlay, can move) | auto-return; muzzle markers spawn tracers |
| Reload | X | `reload` (upper-body overlay, can move) | auto-return; handoff markers |
| Casts | Z / B / N | `cast_directional` (overlay) / `cast_ground` (full body lock) / `cast_self` (overlay) | auto-return |
| Channel | C toggle, Backspace interrupt | `channel_start` → `channel_loop` ↔ `channel_end` or `channel_interrupt` | end/interrupt returns to Normal; interrupt from any valid loop/start point, never teleports to clip start |
| Charge | 6, 7 release, 8 cancel | `charge_start` → `charge_hold` ↔ `charge_release` or `charge_cancel` | release at any time while in Charge; cancel returns safely |
| Deploy | M | `deploy` (full body) | auto-return; `beacon_placed` marker spawns world beacon |
| Uplink | U toggle, Backspace cancel | `uplink_start` → `uplink_loop` ↔ `uplink_end` or `uplink_cancel` | completion/cancel returns to Normal |
| Hits | 0 cycles f/b/l/r; browser `hit_*` | `hit_f/b/l/r` additive layer | 0.3 s, no full-body state change; works while moving |
| Stun | Comma | `stun_start` → `stun_loop` ↔ `stun_end` | toggle end; death/knockdown override |
| Sleep | F6 | `sleep_start` → `sleep_loop` ↔ `sleep_end` | toggle end; death override |
| Knockup | F7 | `knockup_start` → `knockup_air` → `knockdown_back` → `prone_back` | prone loop; getup via Period/Slash |
| Knockdown / getup | Period (front), Slash (back) | same side while Prone → `getup_front/back`; otherwise `knockdown_front/back` → `prone_*` | getup returns to Normal |
| Death | Semicolon (front), Quote (back) | `death_front/back` → `dead_front/back` held pose | once only; respawn via Backslash (`respawn`) |
| Dialogue | 9 | `dialogue` (15.23 s) + WAV + face curves | auto-return or interrupted by other actions |
| Reset | R | `ResetCharacterInternal`: clears state, action, beacons, aim, dash/jump, teleports to spawn, plays `idle_combat` | — |

### Conflict resolution rules

* **Front/back knockdown & getup**: `bProneBack` stores which side was knocked down. `Period`/`Slash`
  while already `Prone` on the **same** side starts `getup_<side>`; while `Prone` on the opposite side
  it starts a new `knockdown_<requested side>`. `knockup_start` always lands via `knockdown_back` →
  `prone_back` (found in `ToggleKnockdown(true)` — `getup_back`).
* **Death during cast/jump/dialogue**: `TriggerDeath` has no mode gate other than `Dead`; it stops
  dialogue audio, sets `Mode=Dead`, and immediately replaces base/overlay with `death_*`; dash
  integration stops because the active clip no longer starts with `dash_`, and any jump arc finishes
  within its 0.92 s window while the death animation plays.
* **Death during stun/prone/channel/charge/uplink**: same override; when `dead_*` starts, the held
  dead pose ignores base-finish events so it never falls back to idle.
* **Hit while moving**: implemented as an additive proxy layer (`TriggerHit`), so locomotion base
  continues, feet do not snap, and no mode changes. Face pain is added for 0.32 s.
* **Channel / Charge / Uplink interruption**: `StartOverlayAction` crossfades to the terminal clip
  from the live overlay time; `channel_interrupt`, `charge_cancel`, `uplink_cancel` exist as separate
  authored clips, so interruption never rewinds to the first pose.
* **State overrides**: `UpdateAnimLayers` marks base selection as overridden when
  `Mode ∈ {Stun, Prone, Dead, Dialogue, Sleep, Knockup}` or when a full-body one-shot is active, so
  locomotion never fights a full-body clip for the same bones. Terminal clips use `StartBaseAction`
  with crossfade 0.08–0.10 s.
* **Context states** (per SPEC §8 clarification): fear, charm and taunt reuse the authored travel
  and face states (no extra clips); stasis is represented by Pause (`P`, freezes all layers);
  silence/disarm are host-gameplay flags that suppress the corresponding action triggers without
  changing locomotion (all triggers are funnelled through `TriggerRanged`/`TriggerMelee`/`TriggerCast`,
  so a game host can gate those calls without touching locomotion or rig data).

## 3. Event markers

* Marker definitions are authored per clip and stored in `docs/animation_manifest.json` (frame +
  seconds) and generated into `OperativeData.h` (`GOperativeClips`, `GOperativeMarkers`). Every
  required category has markers: melee hit windows + recovery, muzzle fire, reload handoff, deploy
  attachment/placement/release, cast release, charge/channel transitions, blink vanish, foot contacts
  (loops) and dialogue phrase/cue markers.
* Runtime execution (`ProcessMarkersForClip`) tracks `PrevT` and `CurT` for the base and overlay
  layers separately and keeps a `TSet<int32>` of fired marker indices per layer. A marker fires when
  its time is crossed `(PrevT, CurT]` (time 0 fires on clip start). Markers are never fired twice in
  the same clip instance; the fired set resets on clip change, and for loops only on loop wrap
  (markers at the end of the old loop then the start of the new loop fire in that order). Overlay
  markers are suppressed while the overlay weight is ≤ 0.3 during blending; a new overlay clip has
  its own fired set. Interrupting or crossfading away clears the set for the incoming clip. Because
  marker times are in clip time and `PlayRate` scales clip time, stretching (0.5×–1.5×) stretches
  marker timing consistently and never invents hits.
* Marker side effects: `muzzle_fire*` spawns a tracer at the `emitter_L` bone and flashes the target;
  `*release*`, `*channel_emit*` flash the emitter; `*beacon*placed/release*` spawns the world beacon
  mesh; `blink_vanish` teleports once (`bBlinkTeleported` guard); `hit_*_impact` starts the face
  impact timer. The HUD displays the current clip's markers with `*` for fired markers, plus a
  scrolling event log.

## 4. Aim, locomotion and ground contact

* **Aim grid signs**: yaw indices `0 = left (+60°)`, `1 = center (0°)`, `2 = right (−60°)` relative
  to the actor's facing; pitch indices `0 = down (−35°)`, `1 = level (0°)`, `2 = up (+35°)`. The
  grid file names are `aim_<down|level|up>_<left|center|right>`. The aim layer is upper-body only
  (spine/arms/head), blended at 0.15–0.18 s and blocked while a full-body lock action is running; the
  legs continue to be driven by locomotion/idle base so planted feet never rotate through the floor.
* **Facing independence**: W/A/S/D produce movement in the actor's facing-relative frame; `walk_*`
  and `run_*` exist for all 8 directions + `sprint_f`; `Q/E` rotate the actor at 110°/s while
  gait/aim continue. Reference controller speeds are 150 cm/s (walk), 400 cm/s (run), 650 cm/s
  (sprint forward). Playback speed scales with the action-rate setting (0.5×–1.5×).
* **Root motion**: `dash_f/b/l/r` are authored with 2 m root-bone translation; the controller uses
  the manifest vector (rotated into actor space) and advances actor/capsule by `frac` of clip
  progress each tick, clamped to the room bounds. In-place clips never drift the mesh from the
  capsule.
* **Ground adaptation**: the room exposes a 20° ramp and five 20 cm steps (`GetWorldGround`). The
  showcase samples the analytic ground height/gradient under the actor, smoothly interpolates actor
  Z, pitch and roll, and blends planted locomotion onto it. `GroundZ` is also used when placing the
  deployed beacon.
* **Rate control**: `[` / `]` adjust 0.5×..1.5× in 0.1 steps; the rate is applied to the anim
  instance base/overlay evaluator; markers, root-motion integration and movement speed all use the
  same scaled clip time so contacts and state transitions remain coherent. Pause (`P`) freezes
  animation/audio without losing state.
* **Secondary motion**: `hair_01..03` keys are authored in every action (sway/lag on movement,
  flicks during turns/impacts, restrained follow-through in idle) and exported as regular bone
  animation; there is no runtime physics that can run away. In Blender `rig_controls.bake_secondary`
  offers a deterministic damped-spring rebake for edited actions.

## 5. Showcase inputs

All controls are listed in-app (right HUD panel) and in `README.md`. Summary:
WASD move, Shift run, Ctrl sprint, Q/E rotate facing, Space jump, Alt+W/A/S/D dash, F5 blink,
V toggle aim, arrow keys aim adjust, 1–5 cameras (Close 3/4, Full Front, Full Side, Top-Down,
Face Close-Up), F/G ranged, H/J/K melee, X reload, Z/B/N casts, C channel toggle, Backspace
channel interrupt/cancel uplink, 6/7/8 charge start/release/cancel, U uplink toggle, M deploy,
0 cycle additive hit, Comma stun toggle, F6 sleep start/end, F7 knockup, Period/Slash
knockdown front/back & getup, Semicolon/Quote death front/back, Backslash respawn, T team accent,
L LOD, O team icon marker, I 1/10 instances, P pause, [ / ] play rate, R reset, Tab searchable
browser, End deterministic sequence. Face panel: Home cycles presets/ClipCurves, `-`/`=` hold
blink_L/blink_R, PgUp/PgDn select viseme, Insert hold selected viseme, Delete clears manual face;
9 triggers dialogue with audio.

## 6. Deterministic showcase sequence

`AOperativeShowcase::UpdateSequence` (enabled by `-AutoSequence` command line or `End`) runs a
fixed 23-step timeline and prints `SHOWCASE_TRACE` / `SHOWCASE_SEQUENCE_COMPLETE` log lines and
writes `Saved/ShowcaseSequenceTrace.txt` (a captured run is copied to
`docs/showcase_sequence_trace.txt`). Steps:

0 reset → ready idle; 1 combined forward movement + `aim_level_left` (aim while moving); 2 moving
`ranged_burst` overlay; 3 `melee_1`; 4 `reload`; 5 `channel_start`→`channel_loop`; 6 interrupt
channel midway; 7 `charge_start`→`charge_hold`; 8 `charge_release`; 9 `uplink_start`→`uplink_loop`;
10 `uplink_end`; 11 `deploy`; 12 `blink_out`→teleport→`blink_in`; 13 `jump_start`→`jump_air`→
`jump_land`; 14 `dash_f` root-motion 2 m; 15 `stun_start`→`stun_loop`; 16 `stun_end`;
17 `knockdown_front`→`prone_front`; 18 `getup_front`; 19 `death_back` override→`dead_back`;
20 `respawn`; 21 `dialogue` speech (15.2 s + audio + visemes); 22 `SEQ_END` reset ready state.

The trace records each action, marker event (tracers, muzzle, beacon, blink), clip transitions and
the combined steps so the state machine can be verified deterministically without manual input.
