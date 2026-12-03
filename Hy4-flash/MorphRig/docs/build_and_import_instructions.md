# Build and import instructions

## Environment

Use exactly the installations declared in `environment.json`: Blender 5.1.1
(`/run/current-system/sw/bin/blender`), UE 5.8.3 at
`/home/morpheus/UnrealEngine/5.8.3` through
`/home/morpheus/UnrealEngine/bin/ue-exec`, ffmpeg and eSpeak NG from the Nix
store. Linux x86-64 / Vulkan SM6.

The engine is mounted read-only in this sandbox. `tools/ue-fhs-writable` is a
copy of the supplied `ue-fhs` bubblewrap wrapper with writable overlay binds
for `Engine/Intermediate/Build/BuildCookRun` and `Engine/Intermediate/EditorRuns`;
`tools/ue-exec-writable.sh` uses it. `uebp_EngineSavedFolder` is redirected to
`build/Linux/UATSaved` so the cooker can create its logs. No engine files are
modified.

## One-command build

```bash
cd MorphRig
bash tools/build_linux.sh
```

Output: `build/Linux/MorphRig.sh` plus `Engine/`, `MorphRig/` and the cooked
 pak. Run it with `./build/Linux/MorphRig.sh`.

## Stage-by-stage equivalent

```bash
blender -b --factory-startup -P tools/build_blend.py
blender -b --factory-startup -P tools/write_docs.py
blender -b --factory-startup -P tools/export_and_bake.py

tools/ue-exec-writable.sh '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' \
  MorphRigEditor Linux Development \
  -Project=$PWD/unreal/MorphRig.uproject -WaitMutex -NoHotReloadFromIDE

tools/ue-exec-writable.sh '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' \
  $PWD/unreal/MorphRig.uproject -run=pythonscript \
  -script=$PWD/tools/ue_import.py -nullrhi -unattended -nosplash \
  -stdout -FullStdOutLogOutput

uebp_EngineSavedFolder=$PWD/build/Linux/UATSaved \
  tools/ue-exec-writable.sh '$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh' \
  BuildCookRun -project=$PWD/unreal/MorphRig.uproject -platform=Linux \
  -clientconfig=Development -build -cook -stage -pak -archive \
  -archivedirectory=$PWD/build/Linux -unattended -utf8output -nop4 \
  '-ubtargs=-NoHotReloadFromIDE'
```

## Import details

`tools/ue_import.py` clears `/Game/MorphRig`, imports `Operative.fbx` through
`InterchangeGenericAssetsPipeline` with `import_morph_targets=True`, renames the
96 generated AnimSequences to the required IDs under
`/Game/MorphRig/Animations`, imports LOD1/LOD2 as separate skeletal meshes on
the same skeleton, creates the team-B accent material, imports `dialogue.wav`
as a SoundWave and builds the `ShowcaseRoom` map. `DefaultGame.ini` marks the
whole `/Game/MorphRig` directory as always cooked so runtime `LoadObject`
calls find the mesh and clips in the packaged build.

Verified import results: 96 AnimSequences, 26 morph targets on the main mesh
and both LOD assets, mesh bounds 182.8 cm, 80 deform bones (81 skeleton nodes).

## Verification commands

```bash
# Blender FBX round trip
blender -b --factory-startup -P tools/verify_export.py

# Packaged client, deterministic state trace (headless)
cd build/Linux
./MorphRig.sh -nullrhi -unattended -stdout -ExecCmds=morph.demo

# Packaged client with Vulkan SM6 at 1920x1080
./MorphRig.sh -unattended -stdout -ResX=1920 -ResY=1080 -windowed
```

Frame-time CSV and demo trace are written to `MorphRig/Saved/` inside the
packaged build and copied to `build/Linux/performance/`.
