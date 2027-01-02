# MORPHRIG — Build & Import Instructions

All commands below are relative to the deliverable root `MorphRig/` unless shown otherwise.
`UE_WRAPPER` is the Unreal FHS runtime wrapper from `environment.json`
(`/home/morpheus/UnrealEngine/bin/ue-exec`); inside that wrapper `$UE_ROOT` points at the installed
Unreal Engine 5.8.3. The tool versions provided by the environment are Blender 5.1.1, Unreal Engine
5.8.3, Python 3.13, ffmpeg 8.0 and eSpeak NG 1.52.

## 0. Deliverable layout

```text
MorphRig/
  README.md
  source/{Operative.blend, textures/, audio/, generators/}
  export/{Operative.fbx, Operative_LOD1.fbx, Operative_LOD2.fbx, PowerCell.fbx, Beacon.fbx, animations/, textures/}
  unreal/{MorphRig.uproject, Config/, Source/MorphRig/, Content/Operative/...}
  build/Linux/{MorphRig.sh, MorphRig/...}      # standalone packaged Linux client
  docs/{rig_usage.md, skeleton_and_sockets.json, animation_manifest.json, animation_state_contract.md,
        material_and_lod_report.json, THIRD_PARTY_ASSETS.csv, build_and_import_instructions.md,
        known_issues.md, performance_report.md, showcase_sequence_trace.txt, ...}
  tools/{export_and_bake.py, export_face_curves.py, render_presentation.py, ue_import_assets.py,
         gen_ue_data_header.py, build_linux.sh}
  presentation/{turntable.mp4, motion_showcase.mp4, face_performance.mp4}
```

## 1. Regenerate source assets (optional — already delivered)

> Everything in `source/`, `export/` and `unreal/Content/` is already generated and committed in the
> workspace. These steps reproduce it from the procedural generators.

```bash
# 1) Procedural textures (40 PNGs, max 1024): numpy + Pillow in system Python 3.13
python3 source/generators/gen_textures.py source/textures

# 2) Original dialogue audio + transcript + alignment (uses local eSpeak NG)
#    Set ESPEAK_NG or install espeak-ng (nix-shell -p espeak-ng); no network/paid service is used.
python3 source/generators/gen_dialogue.py
# writes source/audio/dialogue.wav, dialogue.txt, dialogue_alignment.json

# 3) Character, rig, skinning, shape keys, props, materials (Blender 5.1.1, ~3 s)
blender -b --factory-startup -P source/generators/build_character.py -- source/Operative.blend source/textures

# 4) All 96 baked body actions + 96 FACE actions + 24 presets + manifests (30 FPS)
blender -b --factory-startup -P source/generators/build_animations.py -- source/Operative.blend .

# 5) FBX exports (LOD0/1/2, props, 96 animation FBXs), textures, material/LOD & skeleton reports
blender -b --factory-startup -P tools/export_and_bake.py -- .

# 6) Portable facial curve JSON (96 clips, 807 tracks) for Unreal
blender -b --factory-startup -P tools/export_face_curves.py -- .

# 7) C++ data header (clip table, markers, aim presets, viseme events, face curves)
python3 tools/gen_ue_data_header.py
```

`source/generators/build_character.py` embeds `rig_controls.py` and `RIG_QUICKSTART.txt` as text
blocks into `source/Operative.blend`. `tools/export_and_bake.py` always resets the rig control
properties to neutral (FK, scale 1) before exporting.

`gen_textures.py` needs `numpy` and `Pillow`; `gen_dialogue.py` needs `numpy` and eSpeak NG. Both
were run with the system Python 3.13 in this environment.

## 2. Import into Unreal Engine 5.8.3

The Unreal project is `unreal/MorphRig.uproject` (module `MorphRig`, native C++). A fresh import
requires the editor target to be compiled once:

```bash
cd MorphRig
export UE_WRAPPER=/home/morpheus/UnrealEngine/bin/ue-exec
$UE_WRAPPER '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' MorphRigEditor Linux Development \
    -Project="$(pwd)/unreal/MorphRig.uproject" -WaitMutex
```

Then run the headless Python import pipeline (40 textures, 12 materials incl. room materials,
3-LOD `Operative` skeletal mesh with 39 morph targets, 96 AnimSequences, PowerCell/Beacon static
meshes, dialogue SoundWave, ShowcaseMap):

```bash
$UE_WRAPPER '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' \
    "$(pwd)/unreal/MorphRig.uproject" \
    -run=pythonscript -script="$(pwd)/tools/ue_import_assets.py" \
    -unattended -nosplash -nullrhi -stdout -FullStdOutLogOutput
```

The script writes `docs/ue_import_report.json`. Notes:

* Materials `M_Skin`, `M_Hair`, `M_EyeTeeth`, `M_Mouth` (and room/static materials) are created with
  `used_with_morph_targets`, `used_with_skeletal_mesh`, `used_with_static_mesh` usage flags set, so
  Unreal does not substitute the default material for morph-target meshes. Keep this flag when
  editing the materials.
* `viseme_SIL` is an all-zero shape key (silence) and is omitted by the Unreal importer, leaving 39
  morph targets; `OperativeShowcase::UpdateFaceMorphs` maps silence to zero weights.
* The FBX armature object node imports as an extra skeleton root bone `Operative_Rig` above `root`
  (68 bones in Unreal: 67 deform + extra armature root). `root` remains the stable root-motion bone.
* If only the C++ data header (`OperativeData.h`) or module sources changed, rebuild the module
  (step 3) and restage without recooking.

## 3. Build, cook and package the standalone Linux client

```bash
cd MorphRig
tools/build_linux.sh                       # compile game module + cook + stage + pak -> build/Linux
tools/build_linux.sh --skipbuild           # reuse binary
tools/build_linux.sh --skipbuild --skipcook # fast restage using existing cooked content
```

The script:

1. Creates `build/_engine_local`, a writable shadow engine root (symlinks to the read-only engine
   installation, real directories only for `Engine/Intermediate/Build`, `Engine/Programs/AutomationTool/Saved`
   and `Engine/Saved`) and passes `-rootdirectory=build/_engine_local` to UAT. This is required on
   the reference host because the engine mount is read-only while UAT stages into
   `Engine/Intermediate/Build/BuildCookRun`.
2. Compiles `MorphRig` (Linux Development) via `$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh`.
3. Runs `RunUAT.sh BuildCookRun -platform=Linux -clientconfig=Development -stage -pak -archive`.

A cold cook compiles all shaders and takes roughly 20 minutes on the reference host; incremental
code-only rebuild + restage (`-skipcook`) takes about 1–2 minutes. Output is
`build/Linux/MorphRig.sh` plus `build/Linux/MorphRig/Content/Paks/MorphRig-Linux.{pak,ucas,utoc}` and
the game binary at `build/Linux/MorphRig/Binaries/Linux/MorphRig`.

## 4. Run the packaged client

```bash
cd build/Linux
$UE_WRAPPER ./MorphRig.sh -windowed -ResX=1920 -ResY=1080
```

Full in-app controls are shown in the right HUD panel and listed in `README.md` and
`docs/animation_state_contract.md`.

Automation modes (useful for verification; no source changes needed):

```bash
# Deterministic showcase sequence (~40 s game time); writes Saved/ShowcaseSequenceTrace.txt
# and logs SHOWCASE_TRACE / SHOWCASE_SEQUENCE_COMPLETE lines
$UE_WRAPPER ./MorphRig.sh -windowed -ResX=1280 -ResY=720 -nosplash -AutoSequence

# In-engine screenshot after ~2.5 s of gameplay (works on Xvfb where X11 capture of a Vulkan
# swapchain can appear black); quits automatically after saving
$UE_WRAPPER ./MorphRig.sh -windowed -ResX=1280 -ResY=720 -nosplash -AutoShot=/tmp/shot.png

# Performance measurement: 4 s warm-up then 8 s sample at the given resolution, 1 or 10 instances;
# writes Saved/perf_report.txt and logs MORPHRIG_PERF ... ; quits automatically
$UE_WRAPPER ./MorphRig.sh -windowed -ResX=1920 -ResY=1080 -nosplash -AutoPerf -PerfInstances=1
$UE_WRAPPER ./MorphRig.sh -windowed -ResX=1920 -ResY=1080 -nosplash -AutoPerf -PerfInstances=10

# Optional start-state overrides for screenshots / capture automation:
#   -StartClip=<id>  -StartCam=0..4  -StartAmber  -StartAim=<aim_id>  -StartPause
```

`Saved/` is under `build/Linux/MorphRig/Saved/`; UE logs are in `Saved/Logs/MorphRig.log`.

The showcase uses direct dynamic lighting (directional sun + 3 point lights, shadows disabled on
point lights), disables Lumen/ray-traced GI and virtual shadow maps at BeginPlay
(`r.DynamicGlobalIlluminationMethod=0`, `r.ReflectionMethod=0`, `r.Shadow.Virtual.Enable=0`), and
uses MSAA (`r.AntiAliasingMethod=2`, `r.ScreenPercentage=100`). All settings are runtime CVars, no
editor-only components.

## 5. Regenerate presentation videos

```bash
cd MorphRig
# Renders all frames from source/Operative.blend with Cycles (OptiX GPU) and encodes MP4s
blender -b --factory-startup -P tools/render_presentation.py -- all
# or individual passes / encode only:
blender -b --factory-startup -P tools/render_presentation.py -- turntable
blender -b --factory-startup -P tools/render_presentation.py -- motion
blender -b --factory-startup -P tools/render_presentation.py -- face
blender -b --factory-startup -P tools/render_presentation.py -- encode
```

* `turntable.mp4` — 1280×720, 30 FPS, 5.0 s neutral full-body turntable, `idle_relaxed` frame 1,
  neutral face, studio lighting/floor.
* `motion_showcase.mp4` — 960×540, 30 FPS, 26.7 s captioned montage of 29 delivered actions
  (locomotion, jump, dash, attacks, reload/deploy, charge/channel, hit, knockdown/getup, death/
  respawn, aim grid samples, dialogue teaser, victory). Timeline is saved to
  `build/render_frames/motion_timeline.json`.
* `face_performance.mp4` — 1280×720, 30 FPS, 15.24 s close-up of the actual `dialogue` performance
  with `source/audio/dialogue.wav` muxed in sync (AAC 192 kbps).

Frames are cached under `build/render_frames/` and resumed automatically if already present. The
captions use the host `DejaVu Sans` font located via glob/`fc-match`; ffmpeg 8.0 is required for
encoding. These are Cycles renders of the delivered Blender asset/actions (clearly labelled in the
video overlays), not screen captures of the Unreal client; the Unreal real-time result is delivered
separately as the packaged Linux client.

## 6. Verification checklist

* `required_animations.csv` IDs ↔ `docs/animation_manifest.json` entries (96, 85 motion + 11
  poses), `export/animations/*.fbx` (96), Unreal `/Game/Operative/Animations/*` (96).
* Mat/LOD limits: see `docs/material_and_lod_report.json` (LOD0 39,036 / LOD1 20,748 / LOD2 11,223
  tris, 8 material slots, max 5 influences, textures ≤1024).
* Run `-AutoSequence`, `-AutoPerf -PerfInstances=1`, `-AutoPerf -PerfInstances=10`, `-AutoShot` on
  the packaged client and compare with `docs/showcase_sequence_trace.txt`,
  `docs/performance_report.md` and `docs/known_issues.md`.
