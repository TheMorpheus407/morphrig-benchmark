# MorphRig Unreal status

Last update: 2026-12-03 22:10.

## Built
- `MorphRigEditor` (Linux Development): **green** — `unreal/logs/build_editor.log`
- `MorphRig` (Linux Development, game): **green** — `unreal/logs/build_game.log`
- Build command (the engine tree is read only, `-NoHotReloadFromIDE` is required):
  `ue-exec '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' MorphRigEditor Linux Development -project=<proj>/MorphRig.uproject -waitmutex -NoHotReloadFromIDE`
- `tools/build_linux.sh {editor|game|import|package|all}` wraps every step. All
  paths in the script are derived from its own location; the engine wrapper is
  overridden with `MORPHRIG_UE_EXEC`, the export directory with
  `MORPHRIG_SOURCE`.
- Every commandlet runs with `-nullrhi` (the cook with
  `-AdditionalCookerOptions="-nullrhi"`), so the Unreal side never takes
  VRAM from the GPU.

## Import (real export in `MorphRig/export/`, 21:34 export)
- `tools/ue_import.py` — headless, re-runnable, tolerates a partially authored export.
- Command: `bash tools/build_linux.sh import` (deletes and recreates
  `Content/Operative` and `Content/Maps` first, so the showcase map never
  keeps references to deleted assets).
- Log: `unreal/logs/import.log` (last line `IMPORT_DONE`, exit code 0).

### Measured on the 21:34 export
| Fact | Value |
|---|---|
| Skeletal mesh | `/Game/Operative/Operative` |
| Skeleton | `/Game/Operative/Operative_Skeleton` (saved explicitly, see below) |
| Bones | **102**, first bone **`root`**, last bone `socket_fx_ground` |
| Mesh height | **181.20 cm** (no import scale repair; the FBX declares metres and `convert_scene_unit` converts) |
| Skeleton top | **171.40 cm** (`brow_mid_l`) |
| Mesh forward | **+Y** (`ball_l - foot_l` = 0, 1, 0), `*_l` bones at **+X** → matches the contract mapping (x,y,z) -> (x,-y,z) |
| LODs | **3** (screen sizes 1.0 / 0.5 / 0.25) |
| Manifest clips | **96** |
| Body animations | **97** (96 + `additive_base`), **0 missing** |
| Face sweeps | **31** (`/Game/Operative/Face/face_<channel>`) |
| Animations total | **128** |
| Additive clips | **4** (`hit_b`, `hit_f`, `hit_l`, `hit_r`) |
| Root motion clips | **4** (`dash_b`, `dash_f`, `dash_l`, `dash_r`) |
| Event notifies | **146** (one per manifest marker) |
| Key count | the nine `aim_*_*` clips and `dead_back` / `dead_front` import with 2 keys instead of 1 (both keys identical, harmless) |
| Props | `/Game/Operative/Props/SM_Cell`, `/Game/Operative/Props/SM_Beacon` |
| Textures | 22 (`T_<Name>_{BC,ORM,N,E}` + the two team glyphs) |
| Materials | 5 character materials + `M_Operative_TeamIcon` + `M_Operative_Outline`, with TeamA/TeamB instances |
| Audio | `/Game/Operative/Audio/dialogue` (from `export/audio/dialogue.wav`) |
| Assets under `/Game/Operative` | **176** |
| Map | `/Game/Maps/Showcase` |

### Locomotion clock (fixed 2026-12-03)
The locomotion clips were sampled at time 0, so the character never animated
while the capsule moved. The proxy now keeps one phase clock per family
(`IdlePhase`, `WalkPhase`, `RunPhase`, `SprintPhase`), advances them in
`AdvanceLocomotionClocks()` and wraps every sample into the clip length.
The walk / run / sprint cycle runs at `clamp(speed / nominal_speed_cm_s,
0.5, 1.6)`; the nominal speeds come from the manifest (`walk_f` 150,
`run_f` 400, `sprint_f` 650 cm/s). Documented in
`docs/animation_state_contract.md` section 6.1.

## Packaging — **verified**
- `tools/build_linux.sh package` → `MorphRig/build/Linux` (1.1 GB,
  `BUILD SUCCESSFUL`, `unreal/logs/package.log`).
- Verified inside the client container: the mesh, the skeleton, all 96 body
  clips + `additive_base`, the 31 face sweeps, 19 materials, 31 textures,
  both props, `dialogue.uasset` and `MorphRig/Content/Data/*.json`
  (the runtime manifest and face rig, staged as loose files).
- Workarounds for the read only engine tree, all in the script:
  `-nocompileeditor -skipbuildclient` (UBT would otherwise try to clean
  `Engine/Intermediate/EditorRuns`), `uebp_EngineSavedFolder` pointed at
  `unreal/Saved/AutomationTool` (the automation tool writes its commandlet
  logs into the engine tree by default) and a shadow engine root in
  `${TMPDIR:-/tmp}/MorphRig_engine_root` passed as `-rootdirectory=`. The
  shadow has to live outside the project directory, otherwise it is staged
  into the client.
- `Config/DefaultEngine.ini` sets `DefaultGameTarget` and
  `DefaultEditorTarget` (with `-rootdirectory` the automation tool also
  enumerates the engine targets and refuses to guess).
- `Config/DefaultGame.ini` sets `+DirectoriesToAlwaysCook=(Path="Operative")`
  and `+DirectoriesToAlwaysStageAsNonUFS=(Path="Data")` in
  `[/Script/UnrealEd.ProjectPackagingSettings]` — the character assets are
  loaded by path at runtime, so the cooker would not see them.

## Done
- Project, runtime module, C++ controller (anim instance + proxy), character,
  game mode, director, HUD, player controller, Slate control panel, import
  library.
- Import script for the real export: ORM masks (R=AO, G=roughness, B=metallic),
  `flip_green_channel` on the `_N` maps, emissive = E x AccentColor x
  EmissiveStrength, `AccentIcon` on the team instances and on the team icon
  material, texture compression settings that match the material sampler
  types, animation renaming, LOD chain, event notifies, dialogue audio,
  staged manifest + face rig, showcase map.
- Documentation: `unreal/README.md` (keys, switches, rebuild commands),
  `docs/animation_state_contract.md` (states, layers, priorities, events,
  locomotion clock),
  `docs/build_and_import_instructions.md` (the full rebuild chain),
  `docs/ue_notes.md` (import conventions + contract change requests).
- The obsolete `unreal/_placeholder/` (placeholder generator + its logs) is
  removed; all logs live in `unreal/logs/`.

## Next (GPU bound, waits for "GPU FREE")
1. Run the packaged client: map load, character, clip playback, event firing.
2. `-ShowcaseSeq` and check `unreal/Saved/Logs/showcase_trace.txt`.
3. `-PerfReport=20` (`unreal/Saved/Logs/perf_frames.csv`) and
   `-CaptureFrames=<dir>`.
4. The locomotion clock can only be confirmed visually in the running client;
   the offline check is the phase advance in the proxy.

## Known problems / open questions
- The Blender FBX exporter writes the armature object as a bone unless
  `armature_nodetype="NULL"` **and** the armature object is named exactly
  `armature` (fixed in `tools/export_and_bake.py`). With any other name
  Unreal adds a root bone above `root` (103 bones).
- The eleven pose clips import with 2 keys instead of 1 (see the table above);
  harmless, both keys carry the same pose.
