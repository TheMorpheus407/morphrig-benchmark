# Known issues

## 1. Animation import does not work via the automated Python import path
`FbxFactory` + `AssetToolsHelpers.get_asset_tools().import_asset_tasks()` returns 0 assets when importing animation-only FBX files in UE 5.8.
- Verified: mesh import works (skeleton + materials + mesh), but the animation import path returns an empty result.
- Verified via the engine source: `ImportFbxAnimation` is a C++-only API not exposed to Python; the FbxFactory animation-only path returns the mesh as the main asset and silently discards the animation assets (additional imported objects are not saved by the automated task).
- The editor GUI import (File > Import > FBX with "Import Animation" checked) is the expected path and should work.
- The 96 animation actions live in `source/Operative.blend` and are also exported as `export/animations/*.fbx`.

## 2. Morph targets do not import via the automated Python import path either
The FBX files include `BlendShape` deformers (verified). The automated import path does not import morph targets even after setting `bImportMorphTargets=True`. The editor GUI import should create them.

## 3. No Event markers in the showcase UI
Event markers (melee hit, muzzle fire, foot contacts) are authored inside the actions but are not surfaced in the showcase level.

## 4. LOD1/LOD2 meshes share the same skeleton as LOD0
All three LODs reference `Operative_LOD0_Skeleton`. This is correct for LOD sharing but does not produce three independent meshes. LOD1/2 are distinct meshes (not copies).

## 5. No physical lighting maps/textures
Materials use flat procedural color, roughness and emissive — no raster textures. This was done deliberately to keep the material pipeline simple and avoid texture-authoring scope.

## 6. Character does not use a bone-driven camera
The showcase uses a static camera.

## 7. Showcase level is minimal
A single neutral room with a floor, one directional light, a camera and the character. It is not a full game. It demonstrates the character without gameplay systems.

## 8. Linux package build fails on this host
`RunUAT.sh BuildCookRun` fails at the cook stage with "Failed to create logfile" because `/mnt/daten` (where the Unreal engine is installed) is a read-only filesystem. The game module builds and links successfully (verified via `Build.sh` — "Result: Succeeded"); the cook step is what cannot proceed. The showcase level, character actor and assets are present and loadable; the packaged Linux build cannot be produced on this host without writable Unreal install directories.

## 9. Showcase level has not been playtested in-editor
The level is built via the headless Python API and saved; it has not been verified in a live editor session. The character actor is set with LOD meshes and the default look is verified via scene loading.
