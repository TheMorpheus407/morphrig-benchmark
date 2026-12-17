# MorphRig build and import instructions

Exact commands to rebuild the whole pipeline: Blender asset -> Unreal import
-> compiled targets -> packaged Linux client. Every path comes from
`environment.json`; every measurement comes from
`MorphRig/unreal/STATUS.md`.

## 0. Environment

| Tool | Path / version |
|---|---|
| Blender | `/run/current-system/sw/bin/blender`, 5.1.1 (headless: `blender -b --factory-startup -P script.py -- args`) |
| Unreal Engine | 5.8.3, `/home/morpheus/UnrealEngine/5.8.3` |
| Engine runtime wrapper | `/home/morpheus/UnrealEngine/bin/ue-exec` (sets `UE_ROOT` inside the FHS runtime) |
| System python | 3.13.15 (numpy + Pillow for the texture painter) |
| GPU | NVIDIA RTX 5090, Vulkan SM6 |

**Hard rules**

* Never run two Unreal processes at the same time.
* Never run Unreal and Blender at the same time.
* The engine tree is read only: every UBT call needs `-NoHotReloadFromIDE`
  and the automation tool must not be allowed to rebuild the engine targets
  (see section 5).
* Every commandlet (import, cook) runs with `-nullrhi`, so the Unreal side
  never takes VRAM from the GPU.

All commands are run from the project root (`MorphRig/`). The two paths used
below are derived from it, so the pipeline can be rebuilt from any checkout:

```bash
export MORPHRIG_ROOT="$PWD"                                    # MorphRig/
export MORPHRIG_UNREAL="$MORPHRIG_ROOT/unreal"
export MORPHRIG_UE_EXEC="${MORPHRIG_UE_EXEC:-/home/morpheus/UnrealEngine/bin/ue-exec}"
```

`MORPHRIG_UE_EXEC` is the engine wrapper (`ue-exec` enters the FHS runtime
and defines `UE_ROOT`); set it when the engine lives somewhere else.
`MORPHRIG_SOURCE` (default `MorphRig/export`) selects the export directory
for the import. `tools/build_linux.sh` uses the same variables.

## 1. Blender: geometry, textures, bake, export

### 1.1 Paint the textures (no Blender needed)

```bash
cd MorphRig   # the project root
python3 source/generators/textures.py \
    --out source/textures \
    --export export/textures \
    --report docs/texture_report.json
```

Options: `--size N` (texture resolution), `--only Skin,Suit,...` (a subset of
the five material slots), `--preview DIR` (contact sheets). The painter is
pure Python (numpy + Pillow) and derives every map from the generated
geometry, so it stays in sync with the mesh generators.

It writes, for each of Skin / Suit / Armor / Hair / Eyes:

```
T_<Name>_BC.png    base colour (sRGB)
T_<Name>_ORM.png   R = ambient occlusion, G = roughness, B = metallic (linear)
T_<Name>_N.png     tangent space normal, OpenGL convention (+Y = +V) (linear)
T_<Name>_E.png     emissive mask (linear)
```

plus `T_Accent_Icon.png` (chevron, team A) and `T_Accent_Icon_B.png`
(hexagon, team B).

### 1.2 Bake the clips and export the FBX

```bash
cd MorphRig   # the project root
blender -b --factory-startup -P tools/export_and_bake.py -- \
    --report _scratch/export_report.json
```

This single command runs the whole generator chain
(`source/generators/character.py` -> `rig.py` -> `bake.py`):

1. geometry: `character.build(1.0 / 0.5 / 0.25)` -> `LOD0_Operative`,
   `LOD1_Operative`, `LOD2_Operative` plus the props `PropCell` and
   `PropBeacon`;
2. materials: the five slots (Skin, Suit, Armor, Hair, Eyes) wired to the
   painted textures;
3. rig: the control rig and the **102 exported bones**;
4. bake: every clip listed in `required_animations.csv`, the 31 face channel
   sweeps and `additive_base`;
5. save `source/Operative.blend`;
6. export `export/Operative.fbx` (three LODs),
   `export/animations/<id>.fbx` (+ `face_<channel>`, `additive_base`),
   `export/props/SM_*.fbx`;
7. write the manifests `export/animation_manifest.json`,
   `export/face_rig.json` and the copies in `docs/`.

Options: `--clips a,b,c` (bake and export only these clips), `--no-fbx`
(skip the FBX export), `--no-save` (do not write the .blend),
`--blend FILE`, `--report FILE`.

**The export armature object must be named `armature`** (and exported with
`armature_nodetype="NULL"`). Unreal only skips the Blender armature dummy
node when its parent node is called exactly `armature`; with any other name
Unreal creates an extra root bone above `root` and the skeleton has 103
bones instead of 102. See `MorphRig/docs/ue_notes.md`.

### 1.3 Check the clips (optional but recommended)

```bash
cd MorphRig   # the project root
python3 tools/check_clips.py
python3 tools/check_geometry.py
python3 tools/check_uv.py
```

## 2. Unreal: import the export

```bash
rm -rf "$MORPHRIG_UNREAL/Content/Operative" "$MORPHRIG_UNREAL/Content/Maps"
mkdir -p "$MORPHRIG_UNREAL/logs"
MORPHRIG_SOURCE="$MORPHRIG_ROOT/export" \
"$MORPHRIG_UE_EXEC" '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd' \
  "$MORPHRIG_UNREAL/MorphRig.uproject" -run=pythonscript \
  -script="$MORPHRIG_ROOT/tools/ue_import.py" \
  -stdout -FullStdOutLogOutput -unattended -nosplash -nullrhi \
  > "$MORPHRIG_UNREAL/logs/import.log" 2>&1
```

* `MORPHRIG_SOURCE` points at the export directory (default:
  `MorphRig/export`).
* The script is **re-runnable**: it deletes and recreates everything it owns
  under `Content/Operative` and `Content/Maps`.
* It tolerates a partially authored export: missing clips are logged and
  skipped.
* Log: `MorphRig/unreal/logs/import.log`. The last line is
  `[MorphRigImport] IMPORT_DONE` and the commandlet must exit with 0.

The import does: skeletal mesh with three LODs, every animation against the
imported skeleton, the props as static meshes, the textures with the right
sRGB / linear / `flip_green_channel` flags, the five character materials
plus the TeamA/TeamB instances, the team icon and outline materials, the
manifest driven fix ups (root motion, additive base, event notifies), the
staged `Content/Data/*.json` and the showcase map.

### 2.1 Measured import facts (real export)

| Fact | Value |
|---|---|
| Skeletal mesh | `/Game/Operative/Operative` |
| Skeleton | `/Game/Operative/Operative_Skeleton` |
| Bones | 102, first bone `root` |
| Mesh height | 181.20 cm (bounds extent z = 90.60) |
| Mesh forward | (0, 1, 0) = +Y, `*_l` bones at +X |
| LODs | 3 (screen sizes 1.0 / 0.5 / 0.25) |
| Animations | one `AnimSequence` per clip id, e.g. `idle_combat` 73 frames / 2.400 s |
| Face sweeps | `/Game/Operative/Face/face_<channel>`, 31 frames / 1.000 s each |
| Textures | 22 (`_BC`, `_ORM`, `_N`, `_E` + the two glyphs) |
| Materials | 5 character + `M_Operative_TeamIcon` + `M_Operative_Outline`, TeamA/TeamB instances |

## 3. Unreal: build the targets

```bash
cd MorphRig   # the project root

# editor target (needed for the import commandlet)
bash tools/build_linux.sh editor
#   -> /home/morpheus/UnrealEngine/bin/ue-exec '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' \
#        MorphRigEditor Linux Development -project=<abs>/MorphRig/unreal/MorphRig.uproject \
#        -waitmutex -NoHotReloadFromIDE

# game target (needed for the packaged client)
bash tools/build_linux.sh game
#   -> same command with the target "MorphRig"
```

Logs: `MorphRig/unreal/logs/build_editor.log` and
`build_game.log`. Both must end with `Result: Succeeded`.

## 4. Unreal: run it in the editor

```bash
"$MORPHRIG_UE_EXEC" '$UE_ROOT/Engine/Binaries/Linux/UnrealEditor' \
  "$MORPHRIG_UNREAL/MorphRig.uproject" \
  /Game/Maps/Showcase -windowed -ResX=1920 -ResY=1080 -stdout -FullStdOutLogOutput
```

`-ShowcaseSeq` runs the deterministic sequence and quits at the end,
`-PerfReport=20` measures 20 s of frame times,
`-CaptureFrames=<dir>` writes one screenshot per frame.

## 5. Unreal: package the Linux client

```bash
cd MorphRig   # the project root
bash tools/build_linux.sh package
```

which runs

```bash
"$MORPHRIG_UE_EXEC" '$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh' BuildCookRun \
  -project="$MORPHRIG_UNREAL/MorphRig.uproject" \
  -platform=Linux -clientconfig=Development \
  -nocompileeditor -skipbuildclient \
  -cook -stage -pak -archive \
  -archivedirectory="$MORPHRIG_ROOT/build/Linux" \
  -AdditionalCookerOptions="-nullrhi"
```

* `-nocompileeditor` / `-skipbuildclient`: the automation tool must not
  rebuild anything. The engine tree is read only and UBT would try to delete
  files under `Engine/Intermediate/EditorRuns` (the IDE hot reload cleanup),
  which aborts the run with
  `IOException: Read-only file system`. Build the two targets first
  (section 3) and let the automation tool only cook, stage and package.
* Log: `MorphRig/unreal/logs/package.log`. The run must end with
  `BUILD SUCCESSFUL`.
* Output: `MorphRig/build/Linux/MorphRig.sh` plus `MorphRig/` (the pak) and
  `Engine/` (the shared runtime).
* The script also does three things that the raw command above does not:
  1. it points `uebp_EngineSavedFolder` at
     `MorphRig/unreal/Saved/AutomationTool` (the automation tool writes its
     commandlet logs into the read only engine tree by default),
  2. it builds a shadow engine root in `${TMPDIR:-/tmp}/MorphRig_engine_root`
     and passes it as `-rootdirectory`, because the staging step writes
     `StagedBuild_<project>.ini` into the read only
     `Engine/Intermediate/Build/BuildCookRun`. The shadow has to live
     **outside** the project directory, otherwise the automation tool stages
     it into the client,
  3. it passes `-AdditionalCookerOptions="-nullrhi"` so the cooker does not
     take VRAM from the GPU.

### 5.0 Project settings the packaging needs

| Setting | Where | Why |
|---|---|---|
| `DefaultGameTarget=MorphRig`, `DefaultEditorTarget=MorphRigEditor` | `unreal/Config/DefaultEngine.ini`, `[/Script/BuildSettings.BuildSettings]` | with `-rootdirectory` the automation tool also enumerates the engine targets (`UnrealGame`, `UnrealEditor`, `LiveLinkHub`) and refuses to guess between them |
| `+DirectoriesToAlwaysCook=(Path="Operative")` | `unreal/Config/DefaultGame.ini`, `[/Script/UnrealEd.ProjectPackagingSettings]` | the mesh, the animations, the face sweeps, the props and the audio are loaded **by path** at runtime, so the cooker does not see the references and would leave them out of the client. The path is relative to `<Project>/Content` |
| `+DirectoriesToAlwaysStageAsNonUFS=(Path="Data")` | same section | stages `animation_manifest.json` and `face_rig.json` as loose files into `<Staged>/MorphRig/Content/Data`, where `FPaths::ProjectContentDir()` finds them |

Both rules are silently ignored when they sit in another ini section.

### 5.1 Run the packaged client

```bash
"$MORPHRIG_ROOT/build/Linux/MorphRig.sh" -windowed -ResX=1920 -ResY=1080 \
  -stdout -FullStdOutLogOutput
```

Useful switches: `-ShowcaseSeq`, `-PerfReport=20`, `-CaptureFrames=<dir>`.

Outputs of the packaged client:

| File | Content |
|---|---|
| `MorphRig/unreal/Saved/Logs/showcase_trace.txt` | the state / event trace of the showcase sequence |
| `MorphRig/unreal/Saved/Logs/perf_frames.csv` | the frame time measurement |

## 6. Everything in one go

```bash
cd MorphRig   # the project root
python3 source/generators/textures.py --out source/textures --export export/textures
blender -b --factory-startup -P tools/export_and_bake.py --
bash tools/build_linux.sh editor
bash tools/build_linux.sh game
bash tools/build_linux.sh import
bash tools/build_linux.sh package
```

`tools/build_linux.sh all` does the Unreal part of that chain (editor, game,
import, package).

## 7. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `IOException: Read-only file system ... Engine/Intermediate/EditorRuns` | UBT ran without `-NoHotReloadFromIDE` | build the targets with `tools/build_linux.sh editor|game`, and package with `-nocompileeditor -skipbuildclient` |
| `UE_ROOT: unbound variable` in a shell script | `UE_ROOT` only exists inside the FHS runtime | single quote the engine paths (`'\$UE_ROOT/...'`) so `ue-exec` expands them |
| The import ignores the FBX import options | Interchange handles FBX by default in 5.8 | the import script disables it (`Interchange.FeatureFlags.Import.FBX 0`) |
| The skeleton has 103 bones and the first bone is `Operative` | the Blender armature object is not named `armature` | rename the export armature (section 1.2) |
| The mesh is 1.81 cm tall | the FBX unit scale was not converted | keep `convert_scene_unit` on the skeletal mesh import data |
| The cook fails on a missing asset | the map references an asset that is not imported yet | re-run the import, then cook again |
| The packaged client cannot find the manifest | the JSON files are not staged | `+DirectoriesToAlwaysStageAsNonUFS=(Path="Data")` in `Config/DefaultGame.ini`, and the import step writes `Content/Data` |
