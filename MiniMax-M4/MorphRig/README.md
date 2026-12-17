# MorphRig - Operative character production

An original adult humanoid cyberpunk **Operative**, fully modelled, textured, rigged, skinned and
animated in Blender 5.1 and integrated into a packaged Unreal Engine 5.8 Linux showcase client.
The character, its rig, its skinning and all 96 required animations were authored for this
assignment by the generators in `source/generators/`; nothing was downloaded as motion, body or
character art (see `docs/THIRD_PARTY_ASSETS.csv`).

## 1. Deliverable map

| SPEC.md path | Location | Content |
|---|---|---|
| `README.md` | `README.md` | this file |
| `source/Operative.blend` | `source/Operative.blend` | editable asset: `LOD0_Operative`, `LOD1_Operative`, `LOD2_Operative`, `OperativeRig` (control rig), `armature` (export skeleton), `PropCell`, `PropBeacon`, `WGT_*` widget shapes, 256 actions, all textures linked |
| `source/textures/` | `source/textures/*.png` | 22 textures: Skin / Suit / Armor at 2048 px, Hair / Eyes at 1024 px, two 256 px team icons |
| `source/audio/dialogue.wav` | `source/audio/dialogue.wav` | spoken performance, 14.197 s, 22.05 kHz mono |
| `source/audio/dialogue.txt` | `source/audio/dialogue.txt` | transcript |
| `source/audio/dialogue_alignment.json` | `source/audio/dialogue_alignment.json` | 34 words, 137 phones, pauses, emotion marks, method and verification notes |
| `source/generators/` | `source/generators/*.py` | geometry, UV atlas, texture painter, skeleton, control rig, pose solver, clip authoring, face rig, bake |
| `export/Operative.fbx` | `export/Operative.fbx` | mesh with three LODs, skeleton, 128 animation takes |
| `export/animations/` | `export/animations/*.fbx` | 96 clip takes, 31 face-channel sweeps, `additive_base` |
| `export/textures/` | `export/textures/*.png` | the same 22 textures |
| `unreal/` | `unreal/MorphRig.uproject`, `Content/`, `Source/`, `Config/` | C++ project, imported assets, showcase map (no Blueprints) |
| `build/Linux/` | `build/Linux/MorphRig.sh` | packaged Linux x86-64 client |
| `docs/rig_usage.md` | `docs/rig_usage.md` | control bones, properties, panel, rebake |
| `docs/skeleton_and_sockets.json` | same | 102 bones, 9 sockets, 31 face channels, axes and units |
| `docs/animation_manifest.json` | same | the 96 entries: action, export file, Unreal asset, frames, duration, loop, root policy, layer, events, entry/exit states |
| `docs/animation_state_contract.md` | same | states, layers, priorities, interrupt rules, events, showcase sequence |
| `docs/material_and_lod_report.json` | same | per-LOD triangles, material slots, texture memory estimate, bone counts |
| `docs/THIRD_PARTY_ASSETS.csv` | same | third-party manifest |
| `docs/build_and_import_instructions.md` | same | full rebuild chain |
| `docs/known_issues.md` | same | known issues and limitations |
| `tools/export_and_bake.py` | `tools/export_and_bake.py` | export driver (bake, .blend, FBX, manifests) |
| `tools/build_linux.sh` | `tools/build_linux.sh` | Unreal build / import / package wrapper |
| `presentation/turntable.mp4` | same | neutral full-body turntable, 1920x1080 |
| `presentation/motion_showcase.mp4` | same | 59-clip motion and state overview, then all 96 entries as a grid |
| `presentation/face_performance.mp4` | same | close-up speech performance with audio and word highlighting |

Additional documents: `docs/asset_contract.md` (Blender/Unreal contract), `docs/face_rig.json`
(channels, presets, visemes, dialogue keys), `docs/texture_report.json`, `docs/ue_notes.md`,
`docs/deformation_tests.png` (seven deformation test poses), `docs/topdown_120px_idle_combat.png`
and `docs/topdown_120px_run_f.png` (top-down readability at about 120 px), `unreal/README.md`
(Unreal-side overview and controls).

## 2. Conventions

| Item | Blender (authoritative source) | Unreal Engine 5.8 |
|---|---|---|
| Units | metres, `scale_length = 1.0` | centimetres |
| Up | +Z | +Z |
| Character forward | -Y | +Y |
| Character left | +X (`*_l` bones) | +X |
| Height | 1.80 m stature; measured LOD0 bounds: feet at z = 0, skin top 1.806 m, hair top 1.812 m | 181.20 cm bounding box, no import-scale repair |
| Timing | 30 FPS authored and baked | runtime interpolation free |
| Root motion | `root` bone translation (dash clips, 2.0 m) | root motion enabled, capsule follows |

## 3. Asset facts

| Item | Value |
|---|---|
| LOD0 / LOD1 / LOD2 triangles | 26,640 / 13,866 / 8,975 for the character (budgets 80,000 / 40,000 / 20,000); the two props add 528 / 388 / 241 |
| Vertices | 13,835 / 7,354 / 4,842 |
| Measured height | 1.812 m bounding box at every LOD (skin top 1.806 m, hair cap +6 mm), feet at z = 0.000 (`tools/check_geometry.py`) |
| Bone influences per vertex | at most 5 (limit 8) |
| Material slots (character + props) | 5: Skin, Suit, Armor, Hair, Eyes |
| Textures | 22 files, at most 2048 px; estimated 56.0 MB compressed |
| Exported bones | 102: 91 deform, 9 socket, 2 prop; `root` is the single root |
| Face | 22 face bones driven by 31 channels; 7 expression presets; 11 visemes |
| Props | `SM_Cell` 160 triangles (forearm cell), `SM_Beacon` 368 triangles (hip dock) |
| Secondary motion | `hair_01..03`, `cable_01..03` |
| Team variants | Team A cyan with a chevron icon, Team B amber with a hexagon icon; optional inverted-hull outline and a floating icon above the head |

The face is bones only (no shape keys). The eyelids follow eye pitch. LOD1 and LOD2 are generated
with a lower detail parameter rather than by decimating LOD0.

## 4. Animation inventory

All 96 required entries exist as a Blender action, an exported take and an Unreal asset, one to
one with `required_animations.csv` and `docs/animation_manifest.json`: 85 motion entries and 11
static poses (nine aim samples and two held death poses). `export/animations/` also holds the 31
face-channel sweeps and the additive base pose.

* **Timing** - 30 FPS; loops duplicate their first frame on the last frame; poses are one frame.
* **Locomotion** - nominal speeds: walk 150 cm/s forward, run 400 cm/s forward (380 diagonals,
  360 strafes, 347 back diagonals, 320 backward), sprint 650 cm/s. The controller scales the
  playback rate by controller speed over the clip's nominal speed.
* **Root motion** - only the four dash clips carry it (2.0 m); the blink clips carry a
  `BlinkTeleport` event and no baked travel.
* **Events** - 146 markers of 41 names: melee windows, muzzle, reload hand-off, deploy attach and
  release, cast release, charge and channel transitions, uplink, blink, jump and land, dash, blade,
  death, respawn, foot contacts and the 34 `SpeechWord` markers of the dialogue.
* **Aim grid** - yaw -60 / 0 / +60 degrees (positive = character left) and pitch -35 / 0 / +35
  degrees (positive = down), as an upper-body layer over the combat stance.

## 5. Rig

The .blend contains a control rig (`OperativeRig`) and the export skeleton (`armature`). The
control rig provides IK/FK arms and legs with matching switches, pole vectors, foot roll with
heel and toe pivots, finger curl / spread and per-finger offsets, torso / neck / head and look-at
controls, root and pelvis separation, clavicle and corrective bones, device controls (blade, cell,
beacon) and baked secondary chains. `docs/rig_usage.md` lists every control bone and property,
the panel operators, the pose-reset command and the rebake commands. A pose can be changed on the
control rig and rebaked without rebuilding the asset.

## 6. Face and speech

`docs/face_rig.json` documents the 31 channels, the seven presets (`expr_neutral`, `expr_joy`,
`expr_anger`, `expr_concern`, `expr_surprise`, `expr_pain`, `expr_focus`) and the eleven visemes
(`vis_sil`, `vis_PP`, `vis_FF`, `vis_AA`, `vis_EE`, `vis_OO`, `vis_TH`, `vis_DD`, `vis_KK`,
`vis_CH`, `vis_RR`) with their channel weights; the viseme names are MorphRig's own and are not
taken from a proprietary standard. The spoken line is:

> Operative online. I'm holding the east lane. Keep the relay dark, and I will stabilize the
> network before they trace us. If the signal drops, fall back to my beacon. Understood? Good.
> Let's move.

The `dialogue` clip (439 frames, 14.6 s) is authored against the delivered audio: phone-driven
lip shapes, jaw scaled by the recording's envelope, gaze changes, one emotional shift from calm
to urgent, and hand gestures.

## 7. Unreal showcase

The project is C++ only. `unreal/README.md` describes the modules, the rebuild commands and the
control panel; `docs/animation_state_contract.md` describes the state machine, the layers, the
priorities and the interrupt rules. Controls (also shown in the client with F1):

```
W A S D  move (body-relative)     Shift sprint      Space jump      Right mouse aim
1 2 3    melee_1 / melee_2 / melee_3                 4 5   ranged_fire / ranged_burst
6 7 8    cast_directional / cast_ground / cast_self  R     reload
C X V    channel start / end / interrupt             Z B N charge start / release / cancel
E        deploy              F G H  uplink start / end / cancel
Q        dash (movement direction)                   T Y   blink_out / blink_in
J K U I  hit_f / hit_b / hit_l / hit_r               O P   stun_start / stun_end
[ ]      sleep_start / sleep_end   ;  knockup_start  '  knockdown_front   \  knockdown_back
, .      getup_front / getup_back  /  death_front   -  respawn
Tab      control panel (clip browser, face sliders, team, LOD, view, playback rate)
F1 help  F2 skeleton  F3 controller values  F4 team  F5/F6 LOD  F7 1/10 instances
F8 reset F9/F10 playback rate  F11 view mode  F12 speech sample
```

Command-line switches of the packaged client: `-ShowcaseSeq` (deterministic sequence, writes a
state and event trace and quits), `-PerfReport=20` (frame-time log), `-CaptureFrames=<dir>`
(screenshot of every frame).

## 8. Rebuilding

All commands are relative to this directory and use the installed Blender and Unreal Engine.

```bash
# 1. textures (about 4.5 min)
python3 source/generators/textures.py --out source/textures --export export/textures \
        --preview _scratch/tex_prev --report docs/texture_report.json

# 2. speech (optional; re-renders the audio and the alignment)
python3 tools/tts/make_dialogue.py

# 3. bake and export: .blend, FBX, takes, manifests, audio copies (about 1 min)
blender -b --factory-startup -P tools/export_and_bake.py -- --report export_report.json

# 4. checks
python3 tools/check_clips.py        # 96 entries: form, duration, loops, IK reach, planted feet, events
python3 tools/check_geometry.py     # LOD budgets, influences, degenerate geometry
python3 tools/check_uv.py           # UV overlap, coverage, texel density
python3 tools/check_delivery.py     # layout, inventory, limits, exports, audio, videos, manifest
blender -b --factory-startup -P tools/check_fbx_takes.py   # re-import all 128 FBX takes, compare with the solver
python3 tools/make_ue_expected_poses.py                      # fixture for the Unreal-side pose check

# 5. Unreal: editor, game target, import, package (all with -nullrhi)
bash tools/build_linux.sh all

# 6. presentation frames and videos (Cycles; about 3 h on the reference host)
blender -b --factory-startup -P tools/render_showcase.py -- --out _scratch/video
python3 tools/make_videos.py
```

`docs/build_and_import_instructions.md` has the same chain with the raw engine commands and the
environment notes.

## 9. How the source was produced

Everything was produced procedurally by the scripts in `source/generators/`; no step was edited
interactively in the Blender UI. The geometry is built from parametric cross-sections and
primitives, the UVs come from a generated atlas, the textures are painted from a height field and
analytic masks, the rig and weights are generated from the skeleton definition, and the clips are
authored in a small pose language and baked by evaluating the control rig. The delivered .blend
already contains the finished asset, so the generators are only needed to change it.

## 10. Verification

| Check | Result |
|---|---|
| `tools/check_clips.py` | 96 required, 96 pass, 0 warnings, 0 failures, no extra clips; planted-foot slide and pelvis world-path guards included |
| `tools/check_geometry.py` | LOD0 26,640 / LOD1 13,866 / LOD2 8,975 triangles, at most 5 influences |
| `tools/check_uv.py` | no overlapping unrelated islands, coverage and texel density reported |
| `tools/check_delivery.py` | layout, inventory against the CSV, limits, exports, audio, videos, third-party manifest |
| `tools/check_fbx_takes.py` | all 128 exported takes re-imported and compared frame by frame with the solver (102 bones each): 128 pass, worst 0.475 mm and 2.65 deg |
| Visual inspection | turntable, head close-ups, the 96-entry grid, the motion montage, the face performance, the deformation sheet, the top-down 120 px check |
| Deformation poses | overhead reach, deep squat, crossed-arm reach, large torso twist, kneeling, planted hand support, closed grip (`docs/deformation_tests.png`) |
| Unreal import | 102 bones with `root` first, 3 LODs, 96 body animations, 31 face sweeps, additive and root-motion flags, 146 notifies, dialogue audio |

## 11. Presentation videos

The three videos are rendered offline with Blender Cycles from the delivered LOD0 asset (the same
mesh, textures and baked rig as `export/`) and say so on screen; they are not a capture of the
packaged client. `turntable.mp4` is the rest pose over 360 degrees. `motion_showcase.mp4` shows
59 representative clips (the first 1.5 s of each) and then every one of the 96 entries in a 4x4
grid, each time-compressed to 1.2 s. `face_performance.mp4` is the full `dialogue` clip with the
delivered audio and word highlighting. The packaged client's own frame capture is written by
`-CaptureFrames` (see `docs/ue_notes.md`).

## 12. Known issues

`docs/known_issues.md` lists everything found while inspecting the real output. The most relevant:

* the face is stylised (simple nose, ear and jaw; hair is a solid cap with strand normals);
* the authoring DSL has two known wrong helpers that every clip was written around; fixing them
  means re-authoring the clips;
* the solver and the Blender rig differ by up to 2.65 degrees on the corrective follow bones over the full clip set (0.56 degrees on the static test poses);
* `vis_TH` is hard to tell from /s/ at game distance and `vis_FF` has no teeth channel;
* the motion montage shows excerpts, and the grid is time-compressed, so neither shows timing.

## 13. Third-party material

Only tools and the speech voice: Piper (MIT) and its `en_US-ljspeech-medium` voice model
(public-domain dataset), espeak-ng inside the Piper archive (GPL-3.0-or-later, used only at
build time), NumPy, Pillow, FFmpeg, Blender and Unreal Engine as installed on the host. The voice
model is shipped unmodified with its model card; the Piper binaries are re-downloaded by
`tools/tts/make_dialogue.py`. Details, checksums and redistribution notes are in
`docs/THIRD_PARTY_ASSETS.csv`.

`_scratch/` holds intermediate renders and logs; it is not needed to rebuild or run anything and
can be deleted.
