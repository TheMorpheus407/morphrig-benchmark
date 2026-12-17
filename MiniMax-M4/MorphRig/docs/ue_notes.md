# Unreal integration notes (MorphRig)

Notes from the Unreal Engine 5.8 side of the MorphRig Operative production.
Everything here was measured against the real Blender export in
`MorphRig/export/` (produced by `tools/export_and_bake.py`).

See also: `docs/animation_state_contract.md` (what the controller does with
the clips) and `docs/build_and_import_instructions.md` (the exact commands).

## 1. Import conventions the Unreal side relies on

| Export fact | Why Unreal needs it | Status |
|---|---|---|
| FBX declares metres (UnitScaleFactor 100) and the importer runs with `convert_scene_unit` | the mesh arrives as 181.20 cm with correct proportions, no import scale repair | verified |
| Mesh objects `Operative`, `Operative_LOD1`, `Operative_LOD2` in one FBX | Unreal builds the LOD group itself | verified (3 LODs, screen sizes 1.0 / 0.5 / 0.25) |
| One animation FBX per clip with exactly one AnimStack named exactly the clip id | the asset is named after the take and lands on `/Game/Operative/Anims/<id>` without renames | verified (97 body takes + 31 face sweeps imported) |
| Texture names `T_<Name>_{BC,ORM,N,E}.png` | the importer resolves the maps by suffix | verified (22 textures) |
| ORM uses the glTF packing (R = AO, G = roughness, B = metallic) | mapped to `MP_AMBIENT_OCCLUSION`, `MP_ROUGHNESS`, `MP_METALLIC` | verified |
| `_N` maps use the OpenGL tangent convention | the importer sets `flip_green_channel = True` | verified |
| `_E` is a grayscale emissive **mask** (linear) | emissive = mask x `AccentColor` x `EmissiveStrength` | verified |
| Props are static meshes with an identity object transform whose origin is the rest head of `socket_cell` / `socket_beacon_dock` | they are attached with an identity relative transform and re-parented by the event markers | verified |
| Blender (x, y, z) -> Unreal (x, -y, z) | the mesh forward is +Y and the `*_l` bones are at +X, exactly as the contract requires | verified (`MESH_FORWARD 0 1 0`) |

### 1.1 Axis and scale mapping in detail

* Blender forward is **-Y**, Unreal forward is **+Y**. The FBX importer mirrors
  Y, so the imported mesh points at +Y. The character actor yaws the mesh
  component by **-90 degrees** (`OperativeCharacter.cpp`) so the actor's +X
  forward matches the mesh +Y.
* The left side (`*_l` bones) stays at **+X** in Unreal.
* Up is +Z in both, and the ground origin is the `root` bone at z = 0.
* The FBX is authored in metres and the import runs with
  `convert_scene_unit = True`, so 1.80 m arrives as 180 cm. The measured
  height is 181.20 cm (the bound box includes the hair and the shoes).

### 1.2 Bone count

102 bones, first bone `root`. See 2.1 for the armature naming rule that this
depends on.

### 1.3 ORM / normal / emissive wiring

```
T_<Name>_ORM.png  (glTF packing, linear)
    R -> ComponentMask -> MP_AMBIENT_OCCLUSION
    G -> ComponentMask -> MP_ROUGHNESS
    B -> ComponentMask -> MP_METALLIC
T_<Name>_N.png    (OpenGL convention) -> TextureSample(SAMPLERTYPE_Normal) -> MP_NORMAL
                                            flip_green_channel = True
T_<Name>_BC.png   (sRGB)             -> MP_BASE_COLOR
T_<Name>_E.png    (linear mask)     -> E x AccentColor x EmissiveStrength -> MP_EMISSIVE_COLOR
```

The textures carry the matching compression settings: `_ORM` and `_E` use
`TC_Masks`, `_N` uses `TC_Normal`, and `_BC` plus the team glyphs stay
sRGB. The sampler type of the texture asset has to match the sampler type of
the material node, otherwise the material does not compile for Vulkan
("Sampler type is Masks, should be Color") and the **default material** is
used at runtime. The import task saves every texture with its default
settings, so the import has to save them again after changing them.

`AccentColor` (vector) and `EmissiveStrength` (scalar, default 4.0) are
parameters on every character material, so the team instances only have to
override the accent colour. `AccentIcon` is a texture parameter on every
team instance (`T_Accent_Icon.png` chevron for team A,
`T_Accent_Icon_B.png` hexagon for team B). The character itself is **not**
modulated by the glyph; only `M_Operative_TeamIcon` (the floating icon above
the head) uses it.

### 1.4 LOD chain

The export writes three mesh objects into one FBX (`Operative`,
`Operative_LOD1`, `Operative_LOD2`). With
`skeletal_mesh_import_data.import_mesh_lods = True` Unreal builds the LOD
group itself: 3 LODs with the screen sizes 1.0 / 0.5 / 0.25.
`UMorphRigImportLibrary::BuildLodChain` exists as a fallback that copies
extra imported meshes into the base mesh, but the real export does not need
it.

### 1.5 Face sweeps

The 31 face channel sweeps are imported as normal animation assets on
`/Game/Operative/Face/face_<channel>` (31 frames, 1.000 s each). The
controller samples a sweep at
`t = (value - min) / (max - min) * play_length` and applies the delta
against the cached neutral pose of the same sweep
(`MorphRigAnimProxyFace.cpp`), so the channels compose additively.

### 1.6 Event import

The manifest events are written onto the imported sequences as
`UMorphRigAnimNotify` objects (`UMorphRigImportLibrary::AddEventNotifies`),
so the markers are visible in the animation editor. The authoritative
dispatch is done by the controller itself (the manifest drives it), so the
notifies are a convenience, not the source of truth.

## 2. Contract change requests

### 2.1 The exported armature object must be named `armature`

**Request:** in `tools/export_and_bake.py`, create the export armature with
`armature_util.build_armature("armature")` and keep `armature_nodetype="NULL"`
in `fbx_common()`.

**Why:** Unreal's `UnFbx::FFbxImporter::GetRootSkeleton`
(`Engine/Source/Editor/UnrealEd/Private/Fbx/FbxMainImport.cpp`) only skips the
Blender armature dummy node when the dummy's parent node is named exactly
`armature` (case insensitive) and its grandparent is the scene root. With any
other name (`Operative` for example) Unreal creates an extra root bone above
the real root, so the imported skeleton has **103** bones and the first bone is
called `Operative` instead of `root`. With `armature` the import gives
exactly **102** bones with `root` on top, which is what contract section 2
requires.

`armature_nodetype="NULL"` alone is not sufficient - both changes together
are needed.

### 2.2 The animation manifest must cover all 96 body clips - CLOSED

**Closed (2026-12-03).** The re-run export writes the full manifest: 96 body
clips plus `additive_base`, and the 31 face sweeps. The import picks up
every clip id of the manifest, so the coverage requirement of contract
section 4 is met. The import still tolerates a partially authored export
(missing clips are logged and skipped), which keeps the pipeline re-runnable
while the export is iterated.

### 2.3 The dialogue audio asset is missing - CLOSED

**Closed (2026-12-03).** The export now writes the speech sample to
`export/audio/dialogue.wav` and the importer copies it to
`/Game/Operative/Audio/dialogue`, which is the path the runtime looks up.
(The importer falls back to `source/audio/dialogue.wav` when the export
folder does not carry the file.)

### 2.4 No other contract changes

Paths, bone names, socket names, event marker names, the ORM packing, the
emissive model, the team variants and the face channel list all match the
current contract and needed no changes.

### 2.5 The nominal speeds of the locomotion clips

The manifest carries a `nominal_speed_cm_s` per clip. The 21:34 export
uses:

| clip | nominal speed |
|---|---|
| `walk_f` | 150 cm/s |
| `run_f` | 400 cm/s |
| `run_fl`, `run_fr` | 380 cm/s |
| `run_l`, `run_r` | 360 cm/s |
| `run_bl`, `run_br` | 347 cm/s |
| `run_b` | 320 cm/s |
| `sprint_f` | 650 cm/s |

The Unreal controller uses the nominal speed of the **base clip of a family**
(`walk_f`, `run_f`, `sprint_f`) as the reference of the locomotion
clock: the cycle is played at `controller speed / nominal speed`, clamped to
0.5 .. 1.6, so the foot contacts track the capsule. The directional clips of
a family share one phase clock, so blending between them does not slide the
feet. See section 6.1 of `docs/animation_state_contract.md`.

### 2.6 Eleven clips import with two keys instead of one - harmless

The nine `aim_*_*` grid clips and the two `dead_back` / `dead_front`
poses are single frame poses in the manifest (1 key) but arrive in Unreal
with two keys. Both keys carry the same pose, so the sampled result is a
still pose either way, and the controller samples these clips at a constant
time. This is listed so that the key count of these clips is not mistaken
for a defect.

## 3. Unreal 5.8 API notes (for whoever touches the importer next)

* `UMaterialExpressionTextureSampleParameter` is **abstract** in 5.8
  (`MaterialExpressionTextureSampleParameter.h`). The concrete node is
  `UMaterialExpressionTextureSampleParameter2D`.
* `USkeletalMesh::GetMaterials()` / `SetMaterials()` are Blueprint
  getters/setters but are **not** exposed to Python. The importer calls
  `UMorphRigImportLibrary::SetMeshMaterials` instead.
* `USkeletalMesh::LODInfo` is not a Python property either; the importer uses
  `UMorphRigImportLibrary::GetMeshLodCount` / `GetMeshLodScreenSizes`.
* `FSkeletalMeshLODInfo::ScreenSize` is an `FPerPlatformFloat` in 5.8, not a
  plain float.
* `ECollisionChannel` is not a `UENUM`, so it is not exposed to Python
  (`unreal.CollisionObjectType` does not exist). StaticMeshActor components
  are WorldStatic by default, which is what the room needs.
* `UAnimSequence::GetDataModelInterface()` is editor only. The importer uses
  it for the frame count and falls back to the runtime safe
  `GetNumberOfSampledKeys()` in a non editor build.
* Interchange handles FBX by default in 5.8 and ignores `FbxImportUI`. The
  importer disables it with the console commands
  `Interchange.FeatureFlags.Import.FBX 0`, `...FBX.ToLevel 0` and
  `Interchange.FeatureFlags.Import.OBJ 0`.
* `FbxImportUI::bConvertSceneUnit` (skeletal mesh import data) is what makes
  the metre based FBX land at the right size.
* The material editor API is `unreal.MaterialEditingLibrary`;
  `create_material_expression`, `connect_material_expressions`,
  `connect_material_property` and `recompile_material` are the four calls
  used to build the material graphs.
* **The FBX importer does not save the skeleton.** Importing the mesh
  with `import_animations = False` creates the skeleton package in memory
  next to the mesh, but the import task only saves the imported object. The
  159 animation sequences reference that skeleton, and the cook aborts with
  `Package /Game/Operative/Anims/... has a dependency on package
  /Game/Operative/Operative_Skeleton which does not exist`. The import saves
  the skeleton explicitly.
* **`LevelEditorSubsystem::NewLevel` does not overwrite an existing
  asset.** The import deletes `/Game/Maps/Showcase` before creating it,
  otherwise the level stays unsaved and the map keeps the references of the
  previous import.
* **Component space composition order.** Unreal composes transforms as
  `A * B` meaning "apply A first, then B". Component space is therefore
  `C_child = L_child * C_parent`, and the local space of a child is
  `C_child * C_parent^-1`. The other order produces plausible but wrong
  numbers (a pelvis at 0.955 cm instead of 95.5 cm), so the proxy, the IK
  and the face delta all use the order above.
## 4. Known Unreal-side limitations

* **Read only engine tree.** Three automation tool workarounds are needed and
  are already in `tools/build_linux.sh`:
  1. `BuildCookRun` must not build anything (`-nocompileeditor
     -skipbuildclient`), otherwise UBT tries to clean
     `Engine/Intermediate/EditorRuns` and aborts with
     `IOException: Read-only file system`. Build the two targets first with
     `tools/build_linux.sh editor` and `tools/build_linux.sh game`.
  2. The automation tool writes its commandlet logs into
     `Engine/Programs/AutomationTool/Saved`, which is read only. The script
     exports `uebp_EngineSavedFolder=<project>/unreal/Saved/AutomationTool`
     to redirect them.
  3. The staging step writes `StagedBuild_<project>.ini` into
     `<EngineRoot>/Engine/Intermediate/Build/BuildCookRun/`, which is read
     only as well. The script builds a shadow engine root (a mirror of the
     engine tree made of symlinks, with a writable `Engine/Intermediate`) in
     `${TMPDIR:-/tmp}/MorphRig_engine_root` and passes it as
     `-rootdirectory=`. The shadow has to live **outside** the project
     directory: the automation tool stages every loose project file into the
     client, so a shadow root inside the project ends up in the package.
* **The project needs an explicit default target.** With `-rootdirectory` the
  automation tool also enumerates the engine targets (`UnrealGame`,
  `UnrealEditor`, `LiveLinkHub`), finds more than one game and editor
  target and refuses to guess. `Config/DefaultEngine.ini` therefore sets
  `DefaultGameTarget=MorphRig` and `DefaultEditorTarget=MorphRigEditor` in
  `[/Script/BuildSettings.BuildSettings]`.
* **The character assets have to be cooked explicitly.** The mesh, the 128
  animation sequences, the 31 face sweeps, the props and the dialogue audio
  are loaded by path at runtime (the manifest drives the clip lookup), so the
  cooker does not see the references and would leave them out of the client.
  `Config/DefaultGame.ini` sets `+DirectoriesToAlwaysCook=(Path="Operative")`
  (relative to `<Project>/Content`) and
  `+DirectoriesToAlwaysStageAsNonUFS=(Path="Data")` for the manifest JSON.
  Both rules have to live in `[/Script/UnrealEd.ProjectPackagingSettings]`;
  in another section they are silently ignored.
* **The controller is C++ only.** An editor AnimBlueprint cannot be built from
  a script, so the whole state machine is a `UAnimInstance` subclass with a
  custom proxy (`MorphRigAnimProxy*`). There are no Blueprint assets and no
  input assets - all input is polled in `Tick`.
* **Aim grid needs the 9 aim poses.** If `aim_<pitch>_<yaw>` is missing the
  grid sample is skipped and the remaining samples are re-weighted.
* **Face needs the sweeps.** Without `face_rig.json` and the sweep clips the
  face stays neutral.
* **The dialogue audio and the full clip coverage are in place** (see
  2.2 and 2.3); the 21:34 export delivered both.
* **The commandlets need `-nullrhi`.** The import commandlet and the
  cooker initialise the RHI otherwise and take VRAM from the GPU, which
  conflicts with the Blender renders that run in parallel. `tools/
  build_linux.sh` passes `-nullrhi` to the import and
  `-AdditionalCookerOptions="-nullrhi"` to the cook; the packaged client
  is the only step that needs the GPU.

## 5. Verified import results (full export, 2026-12-03)

| Measurement | Value |
|---|---|
| Skeletal mesh | `/Game/Operative/Operative` |
| Skeleton | `/Game/Operative/Operative_Skeleton` |
| Bones | 102, first bone `root`, last bone `socket_fx_ground` |
| Mesh height | 181.20 cm (bounds extent z = 90.60) |
| Skeleton top | 171.40 cm (`brow_mid_l`) |
| Mesh forward | (0, 1, 0) = +Y, `*_l` bones at +X |
| LODs | 3 (screen sizes 1.0 / 0.5 / 0.25) |
| Manifest clips | 96 |
| Body animations | 97 (96 + `additive_base`), 0 missing |
| Face sweeps | 31 (`/Game/Operative/Face/face_<channel>`) |
| Animations total | 128 |
| Additive clips | 4 (`hit_b`, `hit_f`, `hit_l`, `hit_r`) |
| Root motion clips | 4 (`dash_b`, `dash_f`, `dash_l`, `dash_r`) |
| Event notifies | 146 (one per manifest marker) |
| Key count | the nine `aim_*_*` clips and `dead_back` / `dead_front` arrive with 2 keys instead of 1 (see 2.6) |
| Textures | 22 |
| Materials | 5 character + team icon + outline, with TeamA/TeamB instances |
| Assets under `/Game/Operative` | 176 |
| Map | `/Game/Maps/Showcase` (re-created on every import) |

Reference pose in component space (the numbers that proved the composition
order, see the note in section 3): `pelvis` 95.5 cm, `head` 161.5 cm,
`foot_l` +9.5 cm and `foot_r` -9.5 cm, `ball_l` 10.5 cm in front of
`foot_l`.
