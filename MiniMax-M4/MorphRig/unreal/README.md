# MorphRig Operative - Unreal Engine 5.8 showcase

This folder is the Unreal side of the MorphRig Operative character production.
Everything is C++ (no Blueprint assets). The project imports the real Blender
export from `MorphRig/export/`, builds the showcase room `/Game/Maps/Showcase`
and packages a standalone Linux client into `MorphRig/build/Linux`.

```
MorphRig/unreal/
  MorphRig.uproject          project
  Config/                    DefaultEngine.ini (game mode, default map), DefaultGame.ini, DefaultInput.ini
  Source/MorphRig/           runtime module (5.8k lines, C++ only)
  Content/Operative/         imported assets (mesh, skeleton, anims, textures, materials, props)
  Content/Maps/Showcase      the showcase level
  Content/Data/              animation_manifest.json + face_rig.json (staged, read at runtime)
  logs/                      build / import / package logs
  build/Linux/               the packaged Linux client (MorphRig/build/Linux)
```

Runtime module overview:

| File | Purpose |
|---|---|
| `MorphRigTypes.h` | shared enums and structs (view mode, team, events, showcase steps) |
| `MorphRigManifest.*` | loads `Content/Data/animation_manifest.json` + `face_rig.json` at runtime |
| `MorphRigAnimInstance.*` | anim instance: state machine, layers, face channels, IK, notifies |
| `MorphRigAnimProxy*.cpp` | the evaluation proxy (locomotion, upper body, face, IK) |
| `MorphRigAnimNotify.*` | `UMorphRigImportLibrary` (import helpers) and the event notify |
| `OperativeCharacter.*` | the character: movement, states, props, camera, polled input |
| `OperativeDirector.*` | the deterministic showcase sequence and its trace |
| `OperativeGameMode.*` | game mode, perf report, frame capture, command line switches |
| `OperativeHUD.*` | canvas HUD: state, clip, events, timeline, overlays |
| `OperativePlayerController.*` | input plumbing for the polled key handling |
| `OperativeControlPanel.*` | Slate panel: searchable clip browser, face sliders, team / LOD / view |
| `MorphRigHelpText.h` | the single source of truth for the key map (printed in-app) |

## Rebuilding from scratch

The engine tree in this environment is read only, so every UBT call needs
`-NoHotReloadFromIDE`. `tools/build_linux.sh` wraps all of it:

```bash
cd MorphRig
bash tools/build_linux.sh editor    # MorphRigEditor target (Linux Development)
bash tools/build_linux.sh game      # MorphRig game target (Linux Development)
bash tools/build_linux.sh import    # headless import of MorphRig/export
bash tools/build_linux.sh package   # cook + package a Linux client
bash tools/build_linux.sh all       # all of the above
```

The raw commands (the engine lives in an FHS runtime, `ue-exec` enters it and
defines `UE_ROOT`):

```bash
# Run from the project root (MorphRig/).  Every path is derived from it, and
# the engine wrapper is overridden with MORPHRIG_UE_EXEC when the engine
# lives somewhere else.
export MORPHRIG_ROOT="$PWD"
export MORPHRIG_UNREAL="$MORPHRIG_ROOT/unreal"
export MORPHRIG_UE_EXEC="${MORPHRIG_UE_EXEC:-/home/morpheus/UnrealEngine/bin/ue-exec}"

# editor
"$MORPHRIG_UE_EXEC" '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' \
  MorphRigEditor Linux Development \
  -project="$MORPHRIG_UNREAL/MorphRig.uproject" -waitmutex -NoHotReloadFromIDE

# game
"$MORPHRIG_UE_EXEC" '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' \
  MorphRig Linux Development \
  -project="$MORPHRIG_UNREAL/MorphRig.uproject" -waitmutex -NoHotReloadFromIDE

# import (re-runnable, deletes and recreates its assets)
rm -rf "$MORPHRIG_UNREAL/Content/Operative" "$MORPHRIG_UNREAL/Content/Maps"
MORPHRIG_SOURCE="$MORPHRIG_ROOT/export" \
"$MORPHRIG_UE_EXEC" '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' \
  "$MORPHRIG_UNREAL/MorphRig.uproject" -run=pythonscript \
  -script="$MORPHRIG_ROOT/tools/ue_import.py" \
  -stdout -FullStdOutLogOutput -unattended -nosplash -nullrhi

# package (cook + stage + pak + archive)
# -nocompileeditor / -skipbuildclient: the engine tree is read only, so the
# automation tool must not rebuild anything (build the targets first).
# uebp_EngineSavedFolder: the automation tool writes its commandlet logs into
# the engine tree by default, which is read only here.
# -nullrhi: the cooker must not take VRAM from the GPU.
mkdir -p "$MORPHRIG_UNREAL/Saved/AutomationTool"
uebp_EngineSavedFolder="$MORPHRIG_UNREAL/Saved/AutomationTool" \
"$MORPHRIG_UE_EXEC" '$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh' BuildCookRun \
  -project="$MORPHRIG_UNREAL/MorphRig.uproject" \
  -platform=Linux -clientconfig=Development \
  -nocompileeditor -skipbuildclient -cook -stage -pak -archive \
  -archivedirectory="$MORPHRIG_ROOT/build/Linux" \
  -AdditionalCookerOptions="-nullrhi"

# run the packaged client
"$MORPHRIG_ROOT/build/Linux/MorphRig.sh" -windowed -ResX=1920 -ResY=1080 \
  -stdout -FullStdOutLogOutput
```

Never run two Unreal processes at the same time. Every commandlet runs with
`-nullrhi`, so the Unreal side never takes VRAM from the GPU (the same
holds for the packaged client, which is the only step that needs a GPU).

## Controls (identical to the in-app F1 overlay)

```
W A S D  move (relative to the body facing)      Shift  sprint
Space    jump          Right mouse  aim (yaw / pitch)
1 2 3    melee_1 / melee_2 / melee_3              4 5   ranged_fire / ranged_burst
6 7 8    cast_directional / cast_ground / cast_self
R        reload
C X V    channel_start / channel_end / channel_interrupt
Z B N    charge_start / charge_release / charge_cancel
E        deploy           F G H  uplink_start / uplink_end / uplink_cancel
Q        dash (current movement direction)        T Y   blink_out / blink_in
J K U I  hit_f / hit_b / hit_l / hit_r
O P      stun_start / stun_end                    [ ]   sleep_start / sleep_end
semicolon knockup_start   quote knockdown_front  backslash knockdown_back
comma    getup_front      period getup_back       slash death_front
hyphen   respawn
Tab      control panel     F1  help overlay      F2  skeleton overlay
F3       control overlay  F4  team toggle        F5/F6  LOD down / up
F7       instance count 1/10   F8  reset         F9/F10  playback rate
F11      cycle view mode  F12  play the speech sample
```

### The control panel (Tab)

A Slate panel is added to the game viewport (so it also works in the packaged
client, no editor UI involved). It contains:

* **Animation browser** - a search box (hint: `walk`, `melee`, ...) and a list
  of every clip in the manifest. Typing filters the list; clicking a row plays
  the clip on the operative.
* **DISPLAY / TEAM / LOD** - `Team A` / `Team B` (accent colour + glyph),
  `Outline`, `Reset`, `LOD auto` / `LOD 1` / `LOD 2` / `LOD 3`,
  `1 operative` / `10 operatives`, the five view modes
  (`3rd person`, `front`, `side`, `top down`, `face close up`) and
  `speech sample`.
* **PLAYBACK RATE (0.5x - 1.5x)** - a slider that drives the global action
  rate of the controller (F9 / F10 do the same in steps of 0.05).
* **FACE CHANNELS** - one slider per face channel from `face_rig.json`
  (31 channels, left and right are separate channels). The sliders write the
  user values of the controller; the expression presets and visemes are added
  on top of them.

### The HUD

The canvas HUD draws the state block (state, active clip, clip time and
duration, playback rate), the event block (the last events with their clip and
time), a timeline, and three overlays: the help overlay (F1, the key map
above), the skeleton overlay (F2, the bone names and the chain) and the
control overlay (F3, the live controller values).

F11 cycles the camera: third person, front full body, side full body, top down
and face close up.

## Command line switches (packaged client)

| Switch | Effect |
|---|---|
| `-ShowcaseSeq` | run the deterministic showcase sequence on start and quit when it ends |
| `-PerfReport=20` | measure 20 s of frame times and write `Saved/Logs/perf_frames.csv` |
| `-CaptureFrames=<dir>` | write a screenshot of every frame into `<dir>` |

The showcase sequence writes its state/event trace to
`MorphRig/unreal/Saved/Logs/showcase_trace.txt`.

## Imported assets

| Kind | Path |
|---|---|
| Skeletal mesh (3 LODs) | `/Game/Operative/Operative` |
| Skeleton | `/Game/Operative/Operative_Skeleton` |
| Body clips | `/Game/Operative/Anims/<id>` (96 ids, one asset per id) |
| Additive base pose | `/Game/Operative/Anims/additive_base` |
| Face channel sweeps | `/Game/Operative/Face/face_<channel>` (31 channels) |
| Materials | `/Game/Operative/Materials/M_Operative_<Skin\|Suit\|Armor\|Hair\|Eyes>` |
| Team instances | `/Game/Operative/Materials/MI_Operative_<set>_TeamA\|TeamB` |
| Team icon material | `/Game/Operative/Materials/M_Operative_TeamIcon` (+ TeamA/TeamB instances) |
| Outline material | `/Game/Operative/Materials/M_Operative_Outline` |
| Textures | `/Game/Operative/Textures/T_<Name>_<BC\|ORM\|N\|E>` |
| Props | `/Game/Operative/Props/SM_Cell`, `/Game/Operative/Props/SM_Beacon` |
| Map | `/Game/Maps/Showcase` |

Material conventions:

* ORM is the glTF packing: **R = ambient occlusion, G = roughness, B = metallic**.
* `_N` maps are authored with the OpenGL tangent convention, so the imported
  textures have `flip_green_channel = True`.
* `_E` is a grayscale emissive **mask**; emissive = mask x `AccentColor` x
  `EmissiveStrength` (default 4.0). The character is not modulated by the
  accent glyph.
* `AccentIcon` is a texture parameter on every team instance:
  `T_Accent_Icon.png` (chevron, team A) / `T_Accent_Icon_B.png` (hexagon,
  team B). The floating icon above the head uses `M_Operative_TeamIcon`.

## Import notes

`tools/ue_import.py` runs headless and is re-runnable. It

1. imports `Operative.fbx` as a skeletal mesh with `import_mesh_lods` and
   `convert_scene_unit` (the FBX declares metres, no scale repair is needed),
2. imports every `animations/*.fbx` as an animation against the imported
   skeleton and renames the asset to the clip id,
3. imports the props as static meshes and the textures (sRGB for `_BC`,
   linear for `_ORM`/`_N`/`_E`, `flip_green_channel` for `_N`),
4. builds the five character materials, the team instances, the team icon and
   the outline material, and assigns them to the mesh slots,
5. applies the manifest fix ups (root motion, additive base, event notifies),
6. stages `animation_manifest.json` and `face_rig.json` into `Content/Data`,
7. builds the showcase map (floor, 20 deg ramp, 20 cm steps, beacon pedestal,
   console stand, back wall, three physics aim targets, motion viewer, player
   start, sun + skylight) and saves it.

See `MorphRig/docs/ue_notes.md` for the export side notes and the contract
requests that came out of the Unreal import.

Related documents:

* `MorphRig/docs/animation_state_contract.md` - states, layers, priorities,
  interrupt rules, events and the showcase sequence.
* `MorphRig/docs/build_and_import_instructions.md` - the full rebuild chain
  (Blender generators -> textures -> export -> import -> build -> package).
* `MorphRig/docs/ue_notes.md` - import conventions and the Unreal 5.8 API
  notes.
