# Build and import

All paths are relative to the `MorphRig` folder.

## Requirements

* Linux x86-64
* Blender 5.1 for exporting
* Unreal Engine 5.8 (built with 5.8.3) with its bundled clang toolchain for importing and packaging
* A Vulkan GPU with Shader Model 6 support for the client

Set one of these before using the scripts:

| Variable | Meaning |
|---|---|
| `UE_ROOT` | Folder of the engine, the one that contains `Engine/` |
| `UE_EXEC` | Wrapper that runs a command inside an Unreal runtime and sets `UE_ROOT` itself (needed on NixOS) |

## Run the packaged client

```
build/Linux/MorphRig.sh                     # on NixOS: "$UE_EXEC" build/Linux/MorphRig.sh
```

`-windowed -ResX=1920 -ResY=1080` selects a window. `F10` or `-MorphShowcase` starts the deterministic showcase.

## Rebuild the client

```
tools/build_linux.sh                        # compile, cook, package into build/Linux
tools/build_linux.sh --import               # re-import export/ and docs/ first
tools/build_linux.sh --config Shipping      # smaller (560 MB instead of 930 MB), same test results
```

The engine must be able to write its derived data cache. The first run compiles shaders and takes several minutes.

## Change an animation and bring it into Unreal

```
blender -b source/Operative.blend --python-exit-code 1 -P tools/export_and_bake.py -- --rebake --only melee_1
blender -b source/Operative.blend --python-exit-code 1 -P tools/export_and_bake.py --          # all clips, meshes, textures, manifests
tools/build_linux.sh --import
```

`export_and_bake.py` options: `--rebake` (evaluate the controls again), `--only a,b`, `--skip-mesh`, `--skip-anim`.
With `--only` the manifest files are left as they are.
A file that is exported again is never byte-identical, because FBX stores a time stamp and new object numbers. With `--rebake` the keys differ by rounding, about 0.01°.

## What the import does

`tools/import_unreal.py` runs headless in the editor and can be repeated. Steps: `tex mat mesh prop anim sound data level links report`, for example:

```
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd" "$PWD/unreal/MorphRig.uproject" -run=pythonscript \
  -script="$PWD/tools/import_unreal.py anim data" -unattended -nullrhi
```

* The FBX files are in centimetres and imported at **scale 1**, without any correction. The FBX importer of the engine is selected by `Interchange.FeatureFlags.Import.FBX=0` in `DefaultEngine.ini`.
* Normal maps are painted in OpenGL convention, the import flips green.
* LOD 1 and 2 come from their own FBX files. Screen sizes: 1.0, 0.32, 0.13.
* The sockets come from `docs/skeleton_and_sockets.json`, the clip library and markers from `docs/animation_manifest.json`, the face mapping from `docs/face_map.json`.
* Result and errors: `unreal/Saved/import_report.json`.

`hit_*` are imported as local-space additive with their own first frame as reference. `dash_*` have root motion enabled.

## Automation switches of the client

| Switch | Effect |
|---|---|
| `-MorphShowcase` | start the showcase |
| `-MorphFixed` | fixed 1/60 s step |
| `-MorphTrace=<file>` | state and event trace, default `Saved/MorphRig/trace.txt` |
| `-MorphTest=<file>` | self test (748 cases), writes a report and exits |
| `-MorphPerf=<folder>` | frame times with 1 and 10 Operatives, exits |
| `-MorphScript=<file>` | text commands, screenshots and real pointer clicks |
| `-MorphCapture=turntable\|motion\|face -MorphOut=<file>` | raw BGRA frames, 30 per second |
| `-MorphInstances=<n>`, `-MorphNoUI` | instance count, no panel |

Add `-RenderOffscreen` to run without a window.

## Presentation videos

`tools/capture_videos.sh` renders the three files in `presentation/` from the packaged client. It needs `ffmpeg`.

## Regenerate the source asset

`tools/regenerate_source.sh` rebuilds mesh, textures, rig and clips from `source/generators/` and replaces `source/Operative.blend` and `source/textures/`. This is optional and took 17 to 25 minutes on the reference host.
Rig, clips and the LOD 0 shape come out identical to the delivered file. LOD 1 and 2 are reduced again: a triangle more or less, at most 1 mm (LOD 1) and 2.5 mm (LOD 2) away from the delivered surface. The packing of the UV islands can differ, so export and import again afterwards.

The speech was made once with:

```
python3 source/generators/make_dialogue_audio.py <en_GB-vctk-medium.onnx> source/audio      # pip: piper-tts onnxruntime numpy scipy
```

The synthesiser is not bit-exact, so a new recording gets new timings. The clip `dialogue` reads `dialogue_alignment.json` when the .blend is regenerated.
