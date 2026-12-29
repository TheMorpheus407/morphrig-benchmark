# Build and import instructions

All commands run from the `MorphRig/` folder. All paths inside the project are relative.

## Requirements

* Blender 5.1.1 (no add-ons beyond the bundled ones).
* Unreal Engine 5.8.3 for Linux, x86-64, with its bundled clang toolchain.
* `UE_ROOT` = the engine directory. On NixOS set `UE_EXEC` to the runtime wrapper instead
  (for example `UE_EXEC=/path/to/ue-exec`); the scripts pass commands through it.
* ffmpeg with libx264 (only for the videos).
* `patchelf` (optional): the build uses it to strip run paths into the engine directory from the packaged binary.
* A GPU with Vulkan SM6 to run the client. Reference host: RTX 5090.
* Only to regenerate the speech: `piper-tts` 1.9.2 with `onnx`, and the voice `en_GB-cori-high`
  (see `THIRD_PARTY_ASSETS.csv`). The generated WAV is included.

## Source to packaged client

| Step | Command | Result |
|---|---|---|
| 0 (optional) speech | `tools/make_dialogue.sh /path/en_GB-cori-high.onnx [python]` | `source/audio/` |
| 1 build the Blender asset | `blender -b --factory-startup -P source/generators/build_operative.py` | `source/Operative.blend`, `source/textures/` (about 4 min) |
| 2 export and bake | `blender -b source/Operative.blend -P tools/export_and_bake.py` | `export/`, three JSON files in `docs/` |
| 3 import, cook, package | `tools/build_linux.sh --import` | `unreal/Content/MorphRig/`, `build/Linux/` |

Step 1 regenerates the file from scratch: it is only needed after changing a generator. After editing clips by
hand use step 2 with `--rebake` (see `rig_usage.md`), then step 3.

`tools/build_linux.sh` without `--import` compiles and packages the Unreal project as delivered.

Unreal uploads a crash report to Epic on its own when an unattended editor run fails, with the editor log (folders,
host name). `unreal/Config/DefaultEditorSettings.ini` turns that off for this project; an interactive editor session
still shows the crash dialog and leaves the choice to you.

If Blender crashes while creating its GPU context in a headless session, add `--gpu-backend vulkan`
(needed on the reference host, whose sandbox X display has no usable GLX).

## Generator modules (`source/generators/`)

| Module | Produces |
|---|---|
| `mg_params`, `mg_skeleton` | proportions, palette, LOD settings; deformation skeleton |
| `mg_meshlib`, `mg_body`, `mg_head`, `mg_hair`, `mg_gear`, `mg_character` | meshes and semantic UVs for each LOD |
| `mg_unwrap` | packs every UV island apart (layout stored in the .blend as `morphrig_uv_layout.json`) |
| `mg_textures`, `mg_materials` | baked maps and Blender materials |
| `mg_morphs`, `mg_blender` | shape keys, visemes, expressions; Blender objects and weights |
| `mg_rig`, `morphrig_ui.py` | control rig; animator panel |
| `anim_core`, `anim_util`, `anim_clip`, `anim_poses` | pose solver, curve sampling, clip description |
| `anim_gait`, `anim_moves`, `anim_combat`, `anim_reactions`, `anim_social`, `anim_aim` | the 96 clips |
| `anim_clearance`, `anim_secondary`, `anim_build`, `anim_rigtest` | arm clearance (torso, head, legs), ponytail, baking, stress poses |
| `make_dialogue.py` | speech audio and alignment |

## Running the showcase client

```sh
build/Linux/MorphRig.sh -windowed -ResX=1920 -ResY=1080
# NixOS:
"$UE_EXEC" "$PWD/build/Linux/MorphRig.sh" -windowed -ResX=1920 -ResY=1080
```

| Option | Effect |
|---|---|
| `-MorphPanel=0` | start with the control panel hidden (`Tab` shows it) |
| `-MorphShowcase` | run the deterministic showcase sequence and write its trace |
| `-MorphTest -MorphExit` | automated behaviour self-test, writes `selftest.txt`, then quits |
| `-MorphInputTest -MorphExit` | injects the mapped keys and clicks the panel widgets, writes `inputtest.txt` |
| `-MorphPerf` | warm up, sample 1 and 10 instances, write the reports (add `-MorphExit` to quit) |
| `-MorphCapture=turntable\|motion\|face\|stills` | record frames or stills (add `-benchmark -fps=30 -MorphExit`) |
| `-MorphOut=DIR` | output folder for traces, reports and captures (default `MorphRig/Saved/MorphShowcase` in the build) |
| `-RenderOffScreen -ForceRes` | run without a window |

`tools/make_videos.sh` records and encodes `presentation/*.mp4` with these options.

## Working in the editor

Compile once, then open the project:

```sh
"$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh" MorphRigEditor Linux Development -project="$PWD/unreal/MorphRig.uproject"
"$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$PWD/unreal/MorphRig.uproject"
```

The showroom map is `/Game/MorphRig/Maps/Showroom`; press Play.

## What the import does (`tools/ue_import.py`)

Rebuilds `/Game/MorphRig` from `export/` and `source/audio/`: textures, materials, the skeletal mesh with LOD1,
LOD2 and morph targets, sockets, the beacon static mesh, 96 animation sequences (facial curves, event notifies,
root motion on the dashes, additive settings on the hits), the dialogue sound, the clip library data asset and
the showroom map. A report is written to `unreal/Saved/MorphImport/report.txt`.

The script turns Unreal's Interchange importer off for FBX and uses the classic FBX importer. Before it finishes it
empties the editor's "imported from" record of every asset, so that the shipped content does not name the build
machine's folders, and reports a problem if any asset still names `export/` or `source/`. **Reimport** in the editor
therefore asks for the file; to refresh the assets run `tools/build_linux.sh --import` again.

## Units, axes and transforms

| | Blender source | Exported FBX | Unreal |
|---|---|---|---|
| Unit | metre | centimetre (data scaled by 100, scene unit scale 0.01) | centimetre |
| Up | +Z | +Y (FBX) | +Z |
| Character front | -Y | +Z (FBX) | +Y in mesh component space; the actor turns the mesh -90 degrees so it faces +X |
| Character left | +X | | +X in component space |
| Origin | ground, between the feet | same | same |

FBX settings: `axis_forward=-Z`, `axis_up=Y`, primary bone axis Y, secondary X, `apply_scale_options=FBX_SCALE_NONE`,
no leaf bones. Unreal imports at uniform scale 1 with no import-scale correction; the standing character is
180 cm (hair reaches 181.7 cm).

## Windows

Nothing in the project depends on Linux: the runtime module uses only engine APIs, and the `.uproject` lists
Linux and Windows as target platforms. A Windows package was not built or tested.
