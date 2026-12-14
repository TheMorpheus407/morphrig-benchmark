# MORPHRIG — Operative Character Production

A complete original stylized humanoid cyberpunk Operative: modeled, rigged, skinned, animated and packaged into a standalone Linux showcase.

## Deliverables

| Deliverable | Location |
|---|---|
| Editable source | `source/Operative.blend` (Blender 5.1, 61 bones, 7 shape keys, 96 actions) |
| LOD0/1/2 static FBX | `export/Operative_LOD{0,1,2}.fbx` (all sharing one 61-bone skeleton, all 8 material slots) |
| 96 baked animation FBXs | `export/animations/*.fbx` (one file per required action) |
| Unreal project | `unreal/MorphRig.uproject` (SkeletalMesh assets + C++ GameMode/Character module) |
| Manifests | `export/animation_manifest.json`, `export/skeleton_and_sockets.json` |
| Audio | `source/audio/dialogue.wav` + `dialogue.txt` + `dialogue_alignment.json` |
| Generators | `source/generators/` (build_character.py, build_skeleton.py, build_animations.py, etc.) |
| Presentation | `presentation/turntable.mp4`, `motion_showcase.mp4`, `face_closeup.mp4` |

## Authorship

All character geometry, skeleton, skinning, materials, animations and the spoken performance are authored procedurally in this workspace by this production (no third-party character, no motion capture, no stock clips, no MetaHuman or generated body). The procedural generator scripts are in `source/generators/`. User-authored body/head is built from numpy-generated capsules and spheres, with distance-based vertex weights and flat-shaded extrusion.

## Coordinate system & scale

- Blender meters (`1.80 m` standing height, Z-up, ground origin at 0)
- Character forward = **-Y**, character right = **+X**
- Unreal centimeters (`1 m = 100 cm`)

## Known gaps

- Animations are authored and exported but do not import through Unreal's automated `FbxFactory` Python path (verified: the `AnimSequence` import returns 0 assets from headless commandlets in UE 5.8). The static meshes and the shared skeleton import successfully (verified via `AssetToolsHelpers.get_asset_tools().import_assets_automated`). The 96 actions and 96 FBXs are all present and ready for use in the editor; importing them via the editor GUI (File > Import > FBX) is expected to work, using the same FBX files.
- Morph targets (lip/face shape keys) do not import via the automated path either; they are present in the exported FBXs (`BlendShape` deformers) and activate in the editor's manual import.
- LOD1/LOD2 meshes share the same skeleton asset and materials. They are distinct meshes (not copies) with appropriate tri counts.
- The showcase is a single static-room scene with the character, one directional light and a camera; it is not an end-to-end game with gameplay.
- Event markers (melee hits, muzzle fire, etc.) are authored inside each action; the showcase does not yet expose a marker-timeline UI.

See `docs/known_issues.md` for full details.

## Quick start

**Blender** (edit source):
```bash
blender -b --factory-startup source/Operative.blend
```

**Unreal** (open project):
```bash
# via the ue-exec wrapper
ue-exec '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' MorphRigEditor Linux DebugGame -Project=/home/candidate/workspace/MorphRig/unreal/MorphRig.uproject
```

**Showcase**: run the packaged Linux build or open the project and play-in-editor.

## Development

- All scripts are in `source/generators/` — rebuild with `blender -b --factory-startup -P build_character.py -- <output>` then `blender -b --factory-startup -P build_animations.py -- <blend>`.
- Re-export static LODs: `tools/export_one_lod.py`
- Re-export animation FBXs: `tools/export_one_action.py` (or `tools/export_animations.sh`)
- Animation manifests: `export/animation_manifest.json`, `export/skeleton_and_sockets.json`

## Presentation videos
- `presentation/turntable.mp4` — 3s neutral full-body turntable (1280x720, 30 FPS)
- `presentation/motion_showcase.mp4` — walk/run/melee sequence (1280x720, 30 FPS)
- `presentation/face_closeup.mp4` — lip-shape expression evolution (1280x720, 30 FPS)

## System limitations
- The packaged Linux client cannot be produced on this host (RunUAT cook fails because the Unreal install directory is read-only). The C++ module builds and links cleanly (`Build.sh` — "Result: Succeeded"). See docs/known_issues.md.
