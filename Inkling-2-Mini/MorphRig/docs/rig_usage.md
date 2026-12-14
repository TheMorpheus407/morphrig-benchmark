# Rig usage guide — Operative

## Coordinate system
- Z-up, character forward = -Y, character right = +X, ground at Z=0
- Blender meters, Unreal centimeters
- Standing height 1.80 m

## Skeleton
- 61 bones, one stable root (`root`) independent from the pelvis
- Connected hierarchy: root -> pelvis -> spine chain -> neck -> head
- Arms: chest -> clavicle -> upper_arm -> lower_arm -> hand -> fingers + thumb
- Legs: pelvis -> thigh -> shin -> foot -> toe
- Face: head -> eye_l/r, brow_l/r, lid_l/r, jaw -> tongue; eye look bones

## Controls
- Arms/legs are FK-driven by pose bones; the showcase does not expose a separate control rig (no IK rig yet)
- Twist/deformation bones are of simple capsule nature; not baked to the Unreal deformation skeleton
- The blend file already contains the finished deformation skeleton and 96 named actions
- Shape keys for the mouth (smile/frown/smirk/pucker/wide/funnel) are present on all three LOD meshes
- `armature_nodetype='LIMBNODE'` in the FBX export makes Unreal treat the root as a skeleton root
- Mesh is parented to the armature (rest-pose deformation); armature posed via pose bones at runtime

## Skinning
- Distance-based weights with cap=8 influence per vertex
- All meshes share one skeleton
- Eye/brow/lid bones are parented to head with zero rest rotation

## Resetting the pose
In the .blend, set all pose bones' rotation_euler = (0,0,0) and location = (0,0,0), and reset all shape keys to 0.0.

## Re-exporting
- `tools/export_one_lod.py` exports the static mesh FBX (includes BlendShape + skeleton)
- `tools/export_one_action.py` exports a single animation FBX (includes armature + animation)
- The animation FBXs import in UE via Editor > Import > FBX > choose SkeletalMesh + Animation options. The automated Python import path returns 0 animation assets in this build (see docs/known_issues.md).
