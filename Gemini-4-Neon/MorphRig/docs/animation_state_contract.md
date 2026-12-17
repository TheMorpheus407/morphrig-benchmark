# MorphRig Animation State Contract & Transition Architecture

This document specifies the runtime animation architecture implemented in `UOperativeAnimInstance` (`unreal/Source/MorphRig/OperativeAnimInstance.h/.cpp`) and `AOperativeCharacter` (`OperativeCharacter.h/.cpp`).

## 1. Coordinate, Scale & Root-Motion Policy
- **Scale:** Blender `1.0 m` -> Unreal `100.0 cm`. Standing height is `180 cm` (`179.79 cm` measured bounds) at import scale `1.0` with no scale repair.
- **Orientation:** Blender front `-Y`, up `+Z`. Character mesh sits inside `ACharacter` capsule (`HalfHeight=90 cm, Radius=36 cm`) at relative location `(0, 0, -90)` and relative rotation `(0, -90, 0)` so character faces UE `+X` forward.
- **In-Place Policy (92 entries):** `root` bone remains strictly at `(0, 0, 0)` (`< 0.5 mm` drift verified). Capsule travel is driven by `UCharacterMovementComponent`.
- **Root-Motion Policy (4 entries: `dash_f`, `dash_b`, `dash_l`, `dash_r`):** `bEnableRootMotion = true` on imported `UAnimSequence`. Nominal horizontal `root` bone displacement is `200 cm` (`2.00 m`) over `0.467 s`. Extracted per-frame via `UAnimSequence::ExtractRootMotionFromRange()` and swept directly onto the character capsule via `AddActorWorldOffset(..., bSweep=true)`.
- **Blink Teleport Rule (`blink_out`, `blink_in`):** Strictly `in_place`. Zero baked travel. Actual capsule relocation occurs strictly when the `blink_teleport` event marker fires at `t = 0.30 s` in `blink_out`.

## 2. Nominal Speeds & 8-Direction Independent Facing
- **Walk:** `150 cm/s` (`walk_f/fl/l/bl/b/br/r/fr`)
- **Run:** `400 cm/s` (`run_f/fl/l/bl/b/br/r/fr`)
- **Forward Sprint:** `650 cm/s` (`sprint_f`, forward sector only)
- **Independent Facing:** `bOrientRotationToMovement = false`. Velocity angle relative to actor forward (`-180..+180 deg`) blends continuously across the 8 directional clips using a shared normalized foot-sync phase `LocoPhase in [0, 1)` scaled proportionally to controller speed to prevent foot skating and blend-tangles.

## 3. Priority Hierarchy & Contradictory-State Prevention
Only **one** full-body state owns lower-body bones at any time. Transitions obey strict priority levels (`UOperativeAnimInstance::GetStatePriority`):

| Priority | State Group | Clips | Override & Exit Rules |
|---|---|---|---|
| `99` | Browser Preview | Any of 96 clips | Interactive motion viewer override; exits cleanly to `Locomotion`. |
| `5` | Terminal Death & Respawn | `death_front -> dead_front`, `death_back -> dead_back`, `respawn` | **Death overrides ANY ongoing nonterminal action (cast, jump, channel, hit, disable) and triggers ONCE.** Cannot restart while dead. Only `respawn` restores living `Locomotion` and resets props/status. |
| `4` | Crowd Control / Disables | `stun_*`, `sleep_*`, `knockback`, `knockup_*`, `knockdown_front/back -> prone_front/back -> getup_front/back` | Interrupts combat/casts/locomotion. `TriggerGetup()` automatically selects `getup_front` from `prone_front` and `getup_back` from `prone_back`. |
| `3` | High-Priority Mobility | `dash_f/b/l/r`, `blink_out -> blink_in`, forced interrupts (`channel_interrupt`, `charge_cancel`, `uplink_cancel`) | Interrupts locomotion and cancelable abilities cleanly via live-pose cross-fade. |
| `2` | Combat, Abilities & Aerials | `melee_1/2/3`, `cast_ground`, `channel_*`, `charge_*`, `deploy`, `uplink_*`, `jump_*`, `fall`, `land_heavy`, `dialogue` | Full-body actions with documented movement/interrupt rules below. |
| `1` | Social | `greet`, `victory`, `defeat` | Immediately cancelable by movement, combat, or higher priority states. |
| `0` | Locomotion & Idles | `idle_relaxed`, `idle_combat`, `idle_wounded`, 8-dir walk/run, `sprint_f`, `start/stop/turn/pivot` | Default grounded state. |

## 4. Movement & Interruption Rules per Ability
- **Moving Upper-Body Layered Actions (`ranged_fire`, `ranged_burst`, `reload`, `cast_directional`, `cast_self`):** Evaluated on an independent upper-body overlay masked from `spine_01` upward (`BlendTwoPosesTogetherPerBone`), allowing full 8-direction walking, running, and strafing with zero lower-body interruption.
- **Melee Combo (`melee_1 -> melee_2 -> melee_3`):** Committed full-body slashes (`Priority 2`); lower-body movement pauses during active slash window, chains smoothly within `1.35 s` window, and can be overridden immediately by `Dash`, `Disables`, or `Death`.
- **Channel (`channel_start -> channel_loop -> channel_end / channel_interrupt`):** Can be stopped cleanly (`channel_end`) or forcibly interrupted (`channel_interrupt`) at **any arbitrary frame** of `channel_start` or `channel_loop` (via `X`, button, movement, disable, or death). Cross-fades smoothly from the live interrupted pose (`PrevClip + PrevTime`) and NEVER teleports back to frame 0.
- **Charge (`charge_start -> charge_hold -> charge_release / charge_cancel`):** Can release (`charge_release`) or cancel (`charge_cancel`) at any arbitrary time during `charge_start` or `charge_hold` via live-pose cross-fade.
- **Uplink (`uplink_start -> uplink_loop -> uplink_end / uplink_cancel`):** Feet remain strictly planted during `uplink_loop`. Moving or pressing `X` triggers `uplink_cancel` smoothly without snapping.
- **Status Modifiers (Section 8):**
  - `Root`: blocks horizontal capsule translation, jump, dash, and blink while permitting upper-body fire/reload/cast/aim.
  - `Silence`: suppresses casts, channel, charge, deploy, and uplink.
  - `Disarm`: suppresses melee and ranged attacks.
  - `Stasis`: freezes animation evaluation clock and holds current pose cleanly.
  - `Fear / Charm / Taunt`: reuse authored directional locomotion and facial expressions with overridden target destination/gaze (no redundant locomotion clips required).

## 5. Aim Grid, Additive Hits, Foot IK & Secondary Motion
- **3×3 AimOffset Grid:** Calibrated at Yaw `-60 / 0 / +60 deg` (`-` = Left, `+` = Right) × Pitch `-35 / 0 / +35 deg` (`-` = Down, `+` = Up). Bilinearly blended across the 9 `aim_*` poses and applied strictly to upper body (`spine_01` and up) so planted legs never rotate through the floor.
- **Directional Additive Hits (`hit_f`, `hit_b`, `hit_l`, `hit_r`):** Converted to local-space additive deltas against reference pose and accumulated via `FAnimationRuntime::AccumulateLocalSpaceAdditivePose`. Layer cleanly over both idle and running without snapping planted feet.
- **Ground Foot IK:** Downward visibility traces under `foot_l` and `foot_r` solve pelvis Z drop and analytical two-bone leg IK (`thigh -> calf -> foot`) plus clamped ankle slope pitch/roll (`<= 22 deg`), adapting cleanly to `20 deg` ramps and `20 cm` steps without jitter or ankle inversion.
- **Secondary Motion:** Authored damped-spring secondary curves baked into `sec_cable_01..04` and `sec_hair_01..03`, supplemented at runtime by a velocity-clamped spring damper (`max ±18 deg`) that settles smoothly with zero runaway.

## 6. Event Markers & Action-Rate Scaling (`0.5x – 1.5x`)
- All required markers (melee contact windows, 3 distinct burst muzzle fires, reload cell grab/eject/insert/lock, deploy grab/release, cast release, channel/charge/uplink transitions, blink teleport, and footsteps) are stamped onto `AnimSequence` sync markers AND mirrored in `UOperativeAnimInstance::MarkerMap`.
- **Deduplication Guarantee:** Each playback instance assigns a monotonic `ActiveInstanceId` and tracks fired marker indices in `FiredMarkersThisLoop` (reset strictly on clean loop wrap). Cross-fades, mid-clip interrupts, and playback rate scaling (`0.5x–1.5x`) never duplicate events or invent hits.
