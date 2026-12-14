# Build and import instructions

## Blender source
1. Open `source/Operative.blend` in Blender 5.1.
2. All 3 LOD meshes, the skeleton (61 bones) and 96 named actions are inside the file.
3. The mesh is parented to the `OperativeSkeleton` armature; the armature's rotation mode is XYZ, at the ground origin.
4. Rebuild from scratch: `blender -b --factory-startup -P source/generators/build_character.py -- <output.blend>`
5. Re-build animations: `blender -b --factory-startup -P source/generators/build_animations.py -- <blend>` (96 actions) and `blender -b --factory-startup -P source/generators/dialogue_build.py -- <blend> <wav>` (dialogue clip)

## FBX export
Static mesh: `tools/export_one_lod.py <LOD> <output.fbx>` — neutral pose, BlendShape deformers, skeleton included, `armature_nodetype='LIMBNODE'`.
Animation: `tools/export_one_action.py <action_name> <output.fbx>` (or `tools/export_animations.sh`).

## Unreal import
- Static mesh: import via `File > Import > FBX` — tick Skeletal Mesh, Import Animations off.
- Animations: import via `File > Import > FBX` — tick Skeletal Mesh/Animation — animation import is unreliable through the automated Python path (see known_issues.md); the editor GUI import should work.

## Build
```
ue-exec '$UE_ROOT/Engine/Build/BatchFiles/Linux/Build.sh' MorphRigEditor Linux DebugGame -Project=/home/candidate/workspace/MorphRig/unreal/MorphRig.uproject
```
