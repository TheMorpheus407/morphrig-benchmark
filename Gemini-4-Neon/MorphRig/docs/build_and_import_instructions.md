# MorphRig Build, Bake, Import & Packaging Instructions

All commands below assume the parent workspace containing `MorphRig/` and the host environment documented in `environment.json` (NixOS x86-64, Blender 5.1.1, Unreal Engine 5.8.3 via the `ue-exec` wrapper, ffmpeg 8.x).

## 1. Prerequisites & Optional Nix Tools
- **Blender 5.1.1:** `blender` (`/run/current-system/sw/bin/blender`, bundled Python includes `numpy` and `PIL`).
- **Unreal Engine 5.8.3:** Executed through the host `ue-exec` wrapper (e.g. `export UE_EXEC="$HOME/UnrealEngine/bin/ue-exec"`, setting `$UE_ROOT` inside the NixOS FHS runtime).
- **Speech synthesis (only if regenerating `source/audio/dialogue.wav`):**
  ```bash
  nix-shell -p piper-tts espeak-ng
  ```
  Model: `en_US-ljspeech-medium` (Public Domain LJ Speech dataset / MIT Piper weights). Pre-generated WAV, transcript, and exact phoneme alignment are already included in `source/audio/`.

## 2. Regenerating Source Assets from Scratch (Optional)
All source meshes, textures, rig, and 96 animations are already delivered inside `source/Operative.blend` and `source/textures/`. To regenerate procedurally from the Python generators:

```bash
# 1) Generate 23 PBR textures (1K-2K) into source/textures/ and export/textures/
blender -b --factory-startup --python-exit-code 1 -P MorphRig/source/generators/generate_textures.py

# 2) Build Operative.blend (LOD0/1/2, 75-bone DEF + 179-bone Control Rig, 57 shape keys, embedded UI)
blender -b --factory-startup --python-exit-code 1 -P MorphRig/source/generators/build_base_blend.py

# 3) Author editable CTRL_* actions & bake all 96 DEF + Shape-Key slotted actions + animation_manifest.json
blender -b --factory-startup --python-exit-code 1 -P MorphRig/source/generators/build_animations.py
```

## 3. Re-Baking Edited Animations & Exporting FBX
After modifying any editable `CTRL_<id>` action in `source/Operative.blend`:

```bash
# Rebake DEF actions from modified CTRL_* actions and export LOD0/1/2, Beacon prop, and all 96 FBX clips
blender -b --factory-startup --python-exit-code 1 -P MorphRig/tools/export_and_bake.py -- --rebake

# Or export without rebaking (fast):
blender -b --factory-startup --python-exit-code 1 -P MorphRig/tools/export_and_bake.py
```

Outputs written to `MorphRig/export/`:
- `Operative.fbx` (LOD0 skeletal mesh, 7 material slots, 57 morph targets, 75 DEF bones)
- `Operative_LOD1.fbx`, `Operative_LOD2.fbx` (distinct LOD meshes sharing the exact same skeleton)
- `SM_Operative_Beacon.fbx` (standalone deployable beacon prop)
- `animations/<id>.fbx` (all 96 named baked animation clips at 30 FPS)
- `textures/*.png` (23 PBR texture maps)

## 4. Compiling Unreal C++ Module & Importing Assets Headlessly
```bash
export UE_EXEC="${UE_EXEC:-$HOME/UnrealEngine/bin/ue-exec}"

# 1) Compile MorphRigEditor C++ module
"$UE_EXEC" '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' \
  MorphRigEditor Linux Development \
  -project="$(pwd)/MorphRig/unreal/MorphRig.uproject" \
  -waitmutex -NoHotReload -NoLiveCoding

# 2) Headless Unreal Python import (textures, 9 materials, SK_Operative + LOD1/LOD2 + 11 sockets,
#    SM_Operative_Beacon, SW_Dialogue audio, all 96 AnimSequences with root motion & markers, map)
"$UE_EXEC" '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' \
  "$(pwd)/MorphRig/unreal/MorphRig.uproject" \
  -unattended -nop4 -nosplash -NullRHI \
  -run=pythonscript -script="$(pwd)/MorphRig/tools/import_to_unreal.py"
```

## 5. Building & Packaging the Standalone Linux x86-64 Showcase
Run the provided packaging script:
```bash
./MorphRig/tools/build_linux.sh
```
(Or pass `--full` to rebuild everything from Blender generators through Linux packaging in one command.)

## 6. Running the Packaged Linux Showcase Client
Interactive mode (1920×1080):
```bash
"$UE_EXEC" ./MorphRig/build/Linux/MorphRig.sh -ResX=1920 -ResY=1080 -windowed
```
Deterministic automated showcase + benchmark trace (offscreen Vulkan, exits automatically after writing `Saved/Logs/showcase_trace.log` and `Saved/Logs/benchmark_frametimes.json`):
```bash
"$UE_EXEC" ./MorphRig/build/Linux/MorphRig.sh \
  -RenderOffScreen -ResX=1920 -ResY=1080 -AutoShowcase -ExitAfterShowcase -nosound -unattended
```
