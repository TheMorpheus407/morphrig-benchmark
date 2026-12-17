# MorphRig animation state contract (Unreal Engine 5.8)

This document is the authoritative description of what the Unreal controller
does with the MorphRig Operative: which clips serve which state, how layers
blend, who may interrupt whom, how events are dispatched and how the
deterministic showcase sequence exercises all of it.

It is written against the C++ that ships in
`MorphRig/unreal/Source/MorphRig/`; every rule below names the file and the
function that implements it. It is self contained: a reader does not need to
open the source to understand the behaviour, but the citations show where to
look when changing it.

| Concern | Source |
|---|---|
| Layer players, event dispatch, face values | `MorphRigAnimInstance.cpp` |
| Pose composition order | `MorphRigAnimProxyEval.cpp` |
| Locomotion / direction blending | `MorphRigAnimProxyLayers.cpp` |
| Aim grid, upper body, additive hits | `MorphRigAnimProxyLayers2.cpp` |
| Face composition, eye look at | `MorphRigAnimProxyFace.cpp` |
| Foot IK, secondary motion | `MorphRigAnimProxyIK.cpp` |
| Shared constants (directions, speeds, aim grid, bone lists) | `MorphRigProxyInternal.h` |
| Input, movement, camera, root motion | `OperativeCharacter.cpp` |
| Action commands, team / LOD / instance count | `OperativeCharacterCmds.cpp` |
| Showcase sequence | `OperativeDirector.cpp` |
| Manifest and face rig loading | `MorphRigManifest.cpp` |
| Priority ladder, state enum, shared structs | `MorphRigTypes.h` |
| Key map (single source for the F1 overlay) | `MorphRigHelpText.h` |

## 1. Runtime data

The controller never hard codes a clip list. It reads two JSON files that the
importer stages next to the pak
(`MorphRig/unreal/Config/DefaultGame.ini`:
`+DirectoriesToAlwaysStageAsNonUFS=(Path="Data")`):

* `Content/Data/animation_manifest.json` - the clip list, the layer
  (`full_body` / `upper_body` / `additive`), the form
  (`loop` / `one_shot` / `additive` / `pose`), the root motion flag
  (`in_place` / `root_motion`), blend times, nominal speed, loop flag and the
  event markers with their times.
* `Content/Data/face_rig.json` - the 31 face channels, the 7 expression
  presets, the 11 visemes and the dialogue keyframes.

`UMorphRigManifest::Get()` loads both lazily on first use
(`MorphRigManifest.cpp`, `LoadManifest`), resolves every `unreal_asset`
path to an `UAnimSequence` and counts the clips whose asset is missing. A clip
whose asset is missing is simply unavailable: every request for it is refused
with a warning (`MorphRigAnimInstance.cpp`, `RequestCommittedAction` and
friends) and the character keeps whatever it was playing. This is what makes
the controller usable against a partially authored export.

## 2. The layer model

The pose is composed from six sources, applied in this order
(`MorphRigAnimProxyEval.cpp`, `FOperativeAnimInstanceProxy::Evaluate`):

| # | Layer | Source | Mask | Purpose |
|---|---|---|---|---|
| 1 | Locomotion base | `BuildLocomotion` | full body | idle / walk / run / sprint |
| 2 | Manual (browser) | `Frame.ManualClip` | full body | clip browser playback |
| 3 | Transition | `Frame.TransitionClip` | full body | jump start, land, start / stop |
| 4 | Committed | `Frame.CommittedClip` | full body | melee, casts, charge, deploy, uplink, channel, death |
| 5 | Aim grid | `ApplyAimGrid` | upper body mask | aim poses |
| 6 | Upper body action | `ApplyUpperBodyAction` | upper body mask | ranged fire, reload, casts, dialogue |
| 7 | Additive hit | `ApplyHitReaction` | additive on all bones | hit reactions |
| 8 | Face | `ApplyFace` | 22 face bones | face channels |
| 9 | Eye look at | `ApplyEyeLookAt` | eye bones | look at target |
| 10 | Foot IK | `ApplyFootIK` | legs | ground adaptation |
| 11 | Secondary motion | `ApplySecondaryMotion` | hair + cable chains | springs |

The **upper body mask** is every bone that is a descendant of `spine_01`,
with the 22 face bones removed from it (`MorphRigAnimProxy.cpp`,
`EnsureBoneCache`; helper `MorphRigProxy::IsDescendantOf`). Face bones are
composed after the upper body layers so that a full body clip never fights
with the face.

Each layer player (`FMorphRigLayerPlayer`, `MorphRigAnimInstance.h`) owns
its clip id, playback time, previous time, current and target weight, a loop
flag, a priority, a pass counter and the set of event indices it already
fired in the current pass.

### 2.1 Layer lifecycle

`AdvanceLayer` (`MorphRigAnimInstance.cpp`) advances every layer by
`DeltaSeconds * PlaybackRate` (playback rate is clamped to 0.5 .. 1.5):

* The clip time is clamped to the clip duration (manifest `duration_s`, or
  the asset play length as a fallback).
* A looping clip that crosses the end fires the tail of the pass first, wraps
  the time, increments `PassId` and resets the fired-event set, so events
  fire **once per pass** and re-fire on the next wrap.
* A non-looping clip that reaches the end is marked finished, its target weight
  becomes 0 and it blends out.
* The weight moves towards the target with a constant rate of
  `1 / blend_in_s` (or `1 / blend_out_s`); the blend times come from the
  manifest.
* When the weight reaches 0 the layer is deactivated, the clip id is cleared
  and the pass counter is reset.

### 2.2 Entering a layer

`StartLayer` (file local helper in `MorphRigAnimInstance.cpp`) resets the
layer to time 0, weight 0, target weight 1, clears the fired events, and
takes the loop flag from the manifest unless the caller overrides it
(`PlayDirect` can force a loop on or off).

## 3. States

`EOperativeAnimState` (`MorphRigTypes.h`) is the reported state; it is
derived, not stored:

```
CommittedAction  > UpperBodyAction > CommittedAction (manual)
                 > Locomotion (transition) > Locomotion (speed) > Aim > Idle
```

(`UpdatePublicState`, `MorphRigAnimInstance.cpp`.) The HUD shows the state
plus a label: the clip id for action states, otherwise `Walk` / `Run` /
`Sprint` (thresholds 200 and 500 cm/s) or `Aim`.

The clip reported as "active clip" is the most specific playing layer, in the
order committed, manual, upper, transition, hit. With no action layer the HUD
reports the locomotion clip the proxy would pick (`idle_relaxed`,
`idle_combat`, `idle_wounded`, `walk_f`, `run_f`, `sprint_f`).

## 4. Priority ladder and interrupts

`EOperativeStatePriority` (`MorphRigTypes.h`):

| Priority | Meaning | Clips |
|---|---|---|
| 10 | Locomotion | idle / walk / run / sprint |
| 20 | Transition | jump_start, land, start, stop, turn |
| 40 | Upper body | ranged_fire, ranged_burst, cast_*, reload, dialogue, emotes |
| 60 | Committed | melee_1..3, channel_*, charge_*, deploy, uplink_*, blink_*, dash_* |
| 80 | Disabled | stun_*, sleep_*, knockup_*, knockdown_*, getup_*, prone |
| 100 | Terminal | death_*, respawn |

The rule is implemented once, in
`UOperativeAnimInstance::RequestCommittedAction`
(`MorphRigAnimInstance.cpp`):

* A request is refused when a committed action is already running and the new
  priority is **lower** than the running one.
* A request with **equal** priority is accepted: equal priority actions
  replace each other (that is how `channel_interrupt` replaces
  `channel_start`).
* A request with a **higher** priority always wins (death over everything).
* `bForce = true` bypasses the comparison entirely. It is used by the death
  and respawn paths and by the showcase director.

Consequences that matter for the showcase:

* **Channel** is a committed action at priority 60. `channel_start` runs, and
  a second `channel_start` / `channel_interrupt` at the same priority
  replaces it. `channel_end` (key X) replaces it as well. Because the
  replacement is not a snap, see section 5.
* **Uplink** (`uplink_start`, `uplink_loop`, `uplink_end`) is the same
  pattern at priority 60. `uplink_cancel` (key H) ends it.
* **Charge** (`charge_start`, `charge_release`, `charge_cancel`) is the
  same pattern at priority 60.
* A **disabled** state at priority 80 (stun, sleep, knockup, knockdown, getup)
  cannot be interrupted by a normal action at priority 60; only another
  priority 80 or 100 action can take over.
* **Death** at priority 100 wins over everything and cannot be interrupted by
  anything except respawn.

### 4.1 Movement lock

While a committed action is running the character's movement input is ignored
(`OperativeCharacter.cpp`, `PollInput`: `bCanMove = !bCommitted && !bDead`
and `MaxWalkSpeed = 0`). Upper body actions do not lock movement. The body
always rotates to face the camera yaw, independently of the movement direction
(`PollInput`), so the aim direction and the movement direction stay
independent.

## 5. Interrupt blending (no snapping)

When a committed action is replaced by a different clip, the controller must
not snap back to the first frame of the new clip. The mechanism:

1. `RequestCommittedAction` detects the replacement
   (`bInterrupted = Committed.bActive && Committed.ClipId != ClipId`) and sets
   the flag `bCommittedInterrupted`.
2. The flag travels to the worker thread in the frame snapshot
   (`NativeUpdateAnimation` copies it into `FMorphRigAnimFrame`).
3. The proxy stores the pose it is currently showing as
   `InterruptSnapshot` and blends out of it over **0.25 s**
   (`MorphRigAnimProxyEval.cpp`).

`CancelCommittedAction` (used by the interrupt path) does the same thing and
sets the target weight to 0, so the character blends back to locomotion
instead of stopping dead.

## 6. Locomotion blending

`BuildLocomotion` (`MorphRigAnimProxyLayers.cpp`):

1. **Idle** - `idle_wounded` if the character is wounded, else `idle_combat`
   in combat stance, else `idle_relaxed`. If none of the clips exist the
   reference pose is used.
2. **Direction** - the movement direction is converted to an angle that turns
   towards the character left (`atan2(-Right, Forward)`). The two nearest
   of the 8 directions (0, 45, ... 315 degrees; suffixes
   `_f _fl _l _bl _b _br _r _fr`) are blended by their angular distance.
3. **Speed** - the walk set and the run set are built from the same two
   nearest directions and then blended by speed:
   * walk alpha = `clamp(speed / 150)`
   * run alpha = `clamp((speed - 150) / (400 - 150))`
   * sprint alpha = `clamp((speed - 400) / (650 - 400))`, blended against
     the single `sprint_f` clip.

The reference speeds (150 / 400 / 650 cm/s) are in `MorphRigProxyInternal.h`.

### 6.1 Locomotion clock

The locomotion clips are sampled with their own phase clock instead of at
time 0, so the character animates while the capsule moves.

* The proxy keeps one phase clock per locomotion family: `IdlePhase`,
  `WalkPhase`, `RunPhase`, `SprintPhase` (`MorphRigAnimProxy.h`). They
  live on the proxy instance, so they survive the anim instance and are
  advanced exactly once per evaluation.
* `AdvanceLocomotionClocks(DeltaSeconds, SpeedCmS)`
  (`MorphRigAnimProxy.cpp`) advances them:
  * `idle` runs in real time: `IdlePhase += DeltaSeconds`.
  * `walk`, `run` and `sprint` run with the playback rate
    `Clamp(SpeedCmS / nominal_speed_cm_s, 0.5, 1.6)`, where
    `nominal_speed_cm_s` is the nominal speed of the base clip of that
    family, read from the animation manifest (`walk_f` 150, `run_f` 400,
    `sprint_f` 650 cm/s). The fallback values are the constants in
    `MorphRigProxyInternal.h`.
  * The clamp keeps a slow walk from crawling and a sprint from running
    away. At the nominal speed of the family the rate is exactly 1.0.
* Every sample is wrapped into the length of the clip with `WrapPhase`
  (`fmod` plus a positive correction), so a clip shorter than the phase
  loops seamlessly and is never sampled out of range.
* The two directional clips of a set share the phase of their family, so
  blending between directions does not slide the feet.

## 7. Aim grid

`ApplyAimGrid` (`MorphRigAnimProxyLayers2.cpp`) blends a 3 x 3 grid of aim
poses: `aim_<pitch>_<yaw>` with pitch in {down, level, up} (-35, 0, +35
degrees) and yaw in {left, center, right} (-60, 0, +60 degrees).

* The weights are triangular across each axis
  (`MorphRigProxy::AxisWeights`) and the grid sample weight is the product
  of the two axis weights.
* The samples are accumulated as an incremental weighted average.
* The result is applied with the **upper body mask** only, so the planted legs
  never rotate with the aim.
* The overall aim weight is `AimWeight`, which the character interpolates
  towards 1 while the right mouse button is held and back to 0 otherwise
  (interp speed 8).

## 8. Upper body layering

`ApplyUpperBodyAction` (`MorphRigAnimProxyLayers2.cpp`) blends the upper
body clip into the pose with the upper body mask, weighted by the layer
weight. Rules:

* Only one upper body clip plays at a time; a new request replaces the
  running one (same `StartLayer` reset as every other layer).
* Upper body clips never move the legs and never lock the movement input.
* The layer is used by: `ranged_fire`, `ranged_burst`, `cast_directional`,
  `cast_ground`, `cast_self`, `reload`, `dialogue` and the emotes.

## 9. Additive hit reactions

`ApplyHitReaction` (`MorphRigAnimProxyLayers2.cpp`):

* The base pose is the additive base clip `additive_base`
  (`UMorphRigManifest::AdditiveBase`).
* For every bone the delta is computed in the parent frame:
  `Delta = BaseLocal.Inverse() * HitLocal`, and applied as a weighted local
  delta with `ApplyLocalDelta`.
* The weight is the layer weight, so the reaction blends in and out with the
  manifest blend times.
* Hit clips are never masked: they affect the whole body.
* The importer marks the `hit_*` assets as additive against `additive_base`
  (`UMorphRigImportLibrary::MarkAditive`), so they also read correctly in
  the animation editor.

## 10. Root motion policy

* The manifest field `root_motion` decides per clip. `in_place` clips never
  move the capsule; `root_motion` clips (the dash family) do.
* The proxy evaluates the committed clip **with** root motion extraction when
  the manifest says `root_motion` (`MorphRigAnimProxyEval.cpp`,
  `bCommittedRootMotion`), so the root bone translation does not double up
  with the capsule movement.
* `AOperativeCharacter::ApplyRootMotion` (`OperativeCharacter.cpp`)
  extracts the root delta for the same time range that the layer advanced and
  moves the actor with `AddActorWorldOffset`.
* The importer enables root motion extraction on the imported asset
  (`UMorphRigImportLibrary::SetRootMotionEnabled`).

## 11. Secondary motion

`UpdateSecondaryMotion` (`MorphRigAnimInstance.cpp`) runs a critically
damped spring for six bones: `hair_01..03` and `cable_01..03`.

* Each chain bone is driven by the angular velocity of its parent
  (`head`, `hair_01`, `hair_02`, `spine_03`, `cable_01`, `cable_02`).
* Spring: stiffness 100, damping 20, coupling 0.05 radians of lag per rad/s
  of parent motion, clamped to 0.35 rad (~20 degrees).
* The resulting local rotation offsets are applied to the same bones by
  `ApplySecondaryMotion` (`MorphRigAnimProxyIK.cpp`).

## 12. Foot IK (slope and step adaptation)

* The character traces from 30 cm above the foot to 45 cm below it
  (`OperativeCharacter.cpp`, `UpdateFootIK`), which covers a 20 cm step up
  as well as small drops.
* A hit is only accepted when the surface slope is **20 degrees or less**;
  steeper surfaces are ignored and the foot keeps its animation pose.
* The target is smoothed with `VInterpTo` (speed 20) so the foot does not
  jitter.
* The proxy rotates thigh / calf / foot towards the target with a two bone IK
  solve (`MorphRigAnimProxyIK.cpp`). The pelvis is offset when both legs
  cannot reach.

## 13. Face system

* 31 channels are declared in `face_rig.json`; each channel has a min, a max
  and a description.
* Each channel has a baked sweep clip `face_<channel>` whose normalised
  time maps the channel range. The sweep is sampled at
  `t = (value - min) / (max - min) * play_length`.
* The **neutral reference** of the sweep (value 0) is cached per channel on
  first use (`MorphRigAnimProxyFace.cpp`, `FaceCache`), and the applied
  value is the **delta** between the sampled pose and the neutral reference,
  so the channels compose additively against the neutral face.
* The composition order (`RebuildFaceChannel` in
  `MorphRigAnimInstance.cpp`) is: user authored slider values, then the
  expression preset weights, then the viseme weights; the result is clamped to
  the channel range.
* `SetExpressionPreset` and `SetViseme` toggle: selecting the same id
  again clears it.
* Eye look at (`ApplyEyeLookAt`) rotates the eye bones towards the world
  target. The gaze axis of the eye bone is detected at runtime from the
  reference pose (`EnsureBoneCache`), so no assumption about the bone axes is
  baked into the code.
* Face bones are excluded from the upper body mask, so the face is composed
  after every body layer.

## 14. Events

### 14.1 Dispatch

`FireEventsInRange` (`MorphRigAnimInstance.cpp`) fires a manifest event
when its time falls in the half open interval `(previous time, current time]`
and it has not fired in the current pass. The layer keeps the indices of the
events it already fired (`FiredEvents`), which gives:

* an event fires **exactly once per playback pass**;
* a looping clip re-fires its events on the next wrap (the set is reset);
* blending or interrupting a clip cannot duplicate an event;
* an interrupted clip does not fire the events it never reached.

The event is dispatched through three channels:

1. `FrameEvents` - drained by the character every frame.
2. `EventLog` - the last 12 entries, shown in the HUD.
3. `OnAnimationEvent` - a Blueprint assignable delegate, bound by the
   character (`OperativeCharacter.cpp`, `HandleAnimationEvent`) to drive
   props, effects and the trace.

### 14.2 Event names and semantics

The names are the contract names (case sensitive). The controller dispatches
whatever the manifest declares; the table says what the Unreal side does with
them.

| Event | Meaning in Unreal |
|---|---|
| `FootContactL`, `FootContactR` | foot plant; used for the step sounds / step timing |
| `MeleeHitStart`, `MeleeHitEnd`, `MeleeRecovery` | the melee damage window |
| `Muzzle` | projectile spawn (`socket_emitter_muzzle`) |
| `ReloadCellOut`, `ReloadCellIn` | detach / attach the cell prop (`socket_cell`) |
| `DeployAttach`, `DeployRelease` | attach / release the beacon prop (`socket_beacon_dock`) |
| `CastRelease`, `CastImpact` | the cast effect and its impact point |
| `ChargeStart`, `ChargeFull`, `ChargeRelease`, `ChargeCancel` | charge phase |
| `ChannelStart`, `ChannelEnd`, `ChannelInterrupt` | channel phase |
| `UplinkStart`, `UplinkEnd`, `UplinkCancel` | uplink phase |
| `BlinkTeleport` | the teleport position is taken here |
| `JumpTakeoff`, `Land` | jump phase, and the foot IK re-ground |
| `DashStart`, `DashEnd` | root motion window |
| `BladeExtend`, `BladeRetract` | the forearm blade extension |
| `DeathImpact`, `RespawnDone` | death / respawn |
| `SpeechWord` | dialogue word boundary (carries `data.word`) |
| `EmotePeak` | the peak of an emote |

The prop re-parenting is implemented in
`OperativeCharacterCmds.cpp`: `ReloadCellOut` detaches `CellProp` and
`ReloadCellIn` re-attaches it to `socket_cell` with an identity relative
transform; `DeployAttach` / `DeployRelease` do the same for `BeaconProp`
and `socket_beacon_dock`.

## 15. The deterministic showcase sequence

`AOperativeDirector` (`OperativeDirector.cpp`) runs a fixed list of steps.
It is started by `-ShowcaseSeq` (`OperativeGameMode.cpp`,
`ParseCommandLine`) and writes a state / event trace to
`MorphRig/unreal/Saved/Logs/showcase_trace.txt`. With `-ShowcaseSeq` the
client quits when the sequence ends.

| # | Step | Duration | What it exercises |
|---|---|---|---|
| 1 | idle_relaxed | 1.5 s | relaxed idle |
| 2 | walk_f | 1.5 s | walk blend, 150 cm/s |
| 3 | run_l | 1.5 s | run blend, 400 cm/s, sideways |
| 4 | aim_while_moving | 2.0 s | aim grid + locomotion at the same time |
| 5 | ranged_while_moving | 1.5 s | upper body layer over locomotion |
| 6 | melee_1 | 1.2 s | committed action, priority 60 |
| 7 | channel_start | 0.8 s | channel starts |
| 8 | channel_loop | 2.0 s | channel replaced by an equal priority action |
| 9 | channel_interrupt | 1.0 s | channel interrupted (equal priority) |
| 10 | charge_start | 1.0 s | charge starts |
| 11 | charge_release | 1.0 s | charge released |
| 12 | charge_cancel | 0.8 s | charge cancelled |
| 13 | reload | 2.0 s | upper body reload + prop re-parenting |
| 14 | deploy | 1.8 s | deploy + beacon attach |
| 15 | uplink_start | 1.0 s | uplink starts |
| 16 | uplink_loop | 1.5 s | uplink loop |
| 17 | uplink_end | 1.0 s | uplink ends |
| 18 | hit_reactions | 2.4 s | additive hit layer |
| 19 | stun | 1.8 s | disabled state, priority 80 |
| 20 | knockup | 1.8 s | disabled state, priority 80 |
| 21 | knockdown | 1.8 s | disabled state, priority 80 |
| 22 | getup | 1.8 s | recovery from a disabled state |
| 23 | death_front | 2.5 s | terminal state, priority 100 |
| 24 | respawn | 2.5 s | terminal state, priority 100 |
| 25 | dialogue_speech | 4.0 s | dialogue clip + face |
| 26 | end | 0.5 s | end of the sequence |

During the sequence the character's own input is ignored
(`bInShowcaseSequence` makes `Tick` call `ApplyScriptedMove` instead of
`PollInput`), so the sequence is reproducible. Every step is written to the
trace together with the state label and the clip, and every event the
controller dispatches is written to the same trace with its time.

## 16. Known gaps

* The clip list in the manifest decides what the showcase can play. Against a
  partially authored export the missing clips are refused and logged
  ("committed action '<id>' not available"); the sequence still runs.
* `dialogue_speech` needs the `dialogue` clip and the speech audio. The
  audio asset (`/Game/Operative/Audio/dialogue`) does not exist yet, so F12
  only plays the animation.
* The face needs `face_rig.json` and the 31 sweep clips to do anything; the
  controller falls back to a neutral face when they are missing.
