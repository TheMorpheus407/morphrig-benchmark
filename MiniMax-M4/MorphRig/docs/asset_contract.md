# MorphRig asset contract (Blender <-> Unreal)

Engineering contract shared by the Blender generators and the Unreal C++ controller.
`docs/skeleton_and_sockets.json` is generated from `source/generators/skeleton_def.py`
and is the authoritative bone/socket list.

## 1. Conventions

| Item | Blender (authoritative source) | Unreal Engine 5.8 |
|---|---|---|
| Units | metres, `unit_settings.scale_length = 1.0` | centimetres |
| Up | +Z | +Z |
| Character forward | **-Y** | **+Y** (import maps Blender (x,y,z) -> UE (x,-y,z)) |
| Character left | +X (bones `*_l`) | +X |
| Height | 1.80 m stature; measured bounds: feet z=0, skin top 1.806 m, hair top 1.812 m | 181.20 cm bounding box, no import-scale repair |
| Timing | 30 FPS authored/baked source | runtime interpolation free |
| Bone axes | Blender bone local +Y = head->tail | preserved by FBX import (no force-front-x) |

Mesh component inside the character actor is yawed -90 degrees so the actor's
+X forward matches the mesh +Y forward (standard UE character layout).

## 2. Skeleton

* 102 exported bones: 91 deform bones, 9 socket bones, 2 prop bones.
* `root` is the single stable root at the ground origin; `pelvis` is its child.
  Root motion (dash clips) is carried by `root` translation only.
* Face: 22 deform bones driven by 31 named channels (section 5).
* Secondary motion chains: `hair_01..03`, `cable_01..03`.
* Forearm blade: `blade_01`/`blade_02`; rest pose = retracted, extend by
  translating `blade_01` +0.25 m along its local +Y.
* Sockets (exported as bones, attach with `AttachToComponent(..., SocketName)`):
  `socket_hand_l`, `socket_hand_r`, `socket_emitter_muzzle`, `socket_blade_base`,
  `socket_blade_tip`, `socket_cell`, `socket_beacon_dock`, `socket_fx_core`,
  `socket_fx_ground`.
* Prop bones `prop_cell` (child of `lowerarm_r`) and `prop_beacon` (child of
  `pelvis`) are animated in the source/baked clips so the Blender playback shows
  real hand contact. In Unreal the props are separate static meshes
  (`SM_Cell`, `SM_Beacon`) attached to the sockets above and re-parented by
  event markers (`ReloadCellOut`/`ReloadCellIn`, `DeployAttach`/`DeployRelease`).

## 3. Asset paths in Unreal

| Kind | Path |
|---|---|
| Skeletal mesh (LOD0 + `_LOD1`/`_LOD2` in one FBX) | `/Game/Operative/Operative` |
| Skeleton | `/Game/Operative/Operative_Skeleton` |
| Body clips (96 IDs, one asset per ID) | `/Game/Operative/Anims/<id>` |
| Additive base pose | `/Game/Operative/Anims/additive_base` |
| Face channel sweeps | `/Game/Operative/Face/face_<channel>` |
| Materials | `/Game/Operative/Materials/M_Operative_<Name>` (+ `MI_..._TeamA/TeamB`) |
| Textures | `/Game/Operative/Textures/T_<Name>_<BC|ORM|N|E>` |
| Props | `/Game/Operative/Props/SM_Cell`, `/Game/Operative/Props/SM_Beacon` |
| Audio | `/Game/Operative/Audio/dialogue` |
| Map | `/Game/Maps/Showcase` |
| Runtime data (staged non-UFS) | `Content/Data/animation_manifest.json`, `face_rig.json` |

Material slots (character + props, <= 8): `Skin`, `Suit`, `Armor`, `Hair`,
`Eyes` (eyeballs, teeth, tongue, inner mouth). Team accent is a material
parameter (`AccentColor`, `AccentIcon` texture, `Outline`), not a mesh change.

## 4. Animation data

`animation_manifest.json` (`schema: morphrig.animations/1`) is the single source
for the controller. Per clip:

```json
{ "id": "walk_f", "form": "loop", "root_motion": "in_place",
  "source_action": "walk_f", "source_file": "source/Operative.blend",
  "export_file": "export/animations/walk_f.fbx",
  "unreal_asset": "/Game/Operative/Anims/walk_f",
  "frame_start": 0, "frame_end": 30, "frame_count": 31,
  "sample_rate": 30, "duration_s": 1.0, "loop": true,
  "layer": "full_body", "root_distance_m": 0.0, "root_direction_blender": [0,-1,0],
  "nominal_speed_cm_s": 150, "playback_rate_range": [0.5, 1.5],
  "blend_in_s": 0.15, "blend_out_s": 0.2,
  "entry_state": "locomotion", "exit_state": "locomotion",
  "events": [ {"name": "FootContactL", "frame": 3, "time_s": 0.1, "data": {}} ],
  "notes": "..." }
```

* `form`: `loop` | `one_shot` | `additive` | `pose`.
* `layer`: `full_body` | `upper_body` | `additive`.
* Loops: last frame duplicates the first (frame_end pose == frame_start pose).
* Poses (aim grid, dead poses): 1 frame, duration 0.
* Root motion clips (`dash_*`): `root` bone carries 2.0 m; Unreal asset has
  root motion enabled; the controller moves the capsule with
  `UAnimSequence::ExtractRootMotion` and evaluates the pose without the root
  translation.
* Additive clips (`hit_*`): authored relative to `additive_base` (idle_combat
  frame 0); Unreal asset is marked additive with that base.
* Event marker names (case-sensitive): `FootContactL`, `FootContactR`,
  `MeleeHitStart`, `MeleeHitEnd`, `MeleeRecovery`, `Muzzle`,
  `ReloadCellOut`, `ReloadCellIn`, `DeployAttach`, `DeployRelease`,
  `CastRelease`, `CastImpact`, `ChargeStart`, `ChargeFull`,
  `ChargeRelease`, `ChargeCancel`, `ChannelStart`, `ChannelEnd`,
  `ChannelInterrupt`, `UplinkStart`, `UplinkEnd`, `UplinkCancel`,
  `BlinkTeleport`, `JumpTakeoff`, `Land`, `DashStart`, `DashEnd`,
  `BladeExtend`, `BladeRetract`, `DeathImpact`, `RespawnDone`,
  `SpeechWord` (data.word), `EmotePeak`.
  Events fire once per playback pass; loops must not re-fire inside the same pass
  and blending/interruption must not duplicate them.

## 5. Face system

* 31 channels (see `skeleton_and_sockets.json` -> `face_channels`), each exported
  as a sweep clip `face_<channel>` whose normalised time maps the channel range
  (min at t=0, max at t=end; only face bones are keyed).
* Controller composes: clip face pose (baked, e.g. `dialogue`) + sum of channel
  deltas (local-space additive against the neutral face pose) + expression
  preset / viseme weights + optional eye look-at target.
* `face_rig.json`: `channels`, `presets` (`expr_neutral`, `expr_joy`,
  `expr_anger`, `expr_concern`, `expr_surprise`, `expr_pain`, `expr_focus`),
  `visemes` (`vis_sil`, `vis_PP`, `vis_FF`, `vis_AA`, `vis_EE`, `vis_OO`,
  `vis_TH`, `vis_DD`, `vis_KK`, `vis_CH`, `vis_RR`), each a map
  channel -> weight, plus `dialogue` keyframes (time -> channel weights).
* Speech: `source/audio/dialogue.wav`, `dialogue.txt`,
  `dialogue_alignment.json` (words + phonemes with times).

## 6. Team variants

`TeamA` (cyan accent, chevron icon) and `TeamB` (amber accent, hex icon):
material instances differ in `AccentColor` and `AccentIcon`; an optional
inverted-hull outline material (`M_Operative_Outline`) and a floating team icon
above the head give a non-colour distinction.

## 7. Runtime behaviour the controller must provide

Locomotion blend (idle / 8-dir walk / 8-dir run / sprint, independent facing and
aim), upper-body layered actions, aim grid blending, additive hits, foot IK on
slope <= 20 deg and steps <= 20 cm, secondary motion springs, state priorities
(death > knockdown/knockup/stun/sleep > committed actions > locomotion),
interruptible channel/uplink/charge without snapping to clip start, action rate
0.5x-1.5x, event dispatch with de-duplication, prop attach/detach by markers,
LOD switching, team switching, and a searchable clip browser.
