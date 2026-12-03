# MORPHRIG — Operative Character Production Asset

Original adult humanoid cyberpunk Operative: authored mesh, rig, skinning, 96 named
animations, facial/viseme rig, synchronized speech, three LODs, Unreal Engine 5
showcase and a standalone Linux x86-64 client.

## Deliverable map

| Required item | Actual location |
|---|---|
| Editable source | `source/Operative.blend` |
| Procedural generators | `tools/lib_character.py`, `tools/lib_anim.py`, `tools/build_blend.py` |
| Generated textures | `source/textures/*.png`, `export/textures/*.png` |
| Dialogue audio / transcript / alignment | `source/audio/dialogue.wav`, `.txt`, `_alignment.json` |
| FBX mesh + all takes | `export/Operative.fbx` |
| Named baked takes (96) | `export/animations/<id>.fbx` |
| LOD FBXs | `export/Operative_LOD1.fbx`, `export/Operative_LOD2.fbx`, `export/Operative_LODs.fbx` |
| Unreal project | `unreal/MorphRig.uproject`, `unreal/Content`, `unreal/Source`, `unreal/Config` |
| Standalone Linux client | `build/Linux/MorphRig.sh` + `build/Linux/Engine`, `build/Linux/MorphRig` |
| Animation manifest | `docs/animation_manifest.json` |
| Skeleton / sockets | `docs/skeleton_and_sockets.json` |
| State contract | `docs/animation_state_contract.md` |
| LOD / material report | `docs/material_and_lod_report.json` |
| Third-party manifest | `docs/THIRD_PARTY_ASSETS.csv` |
| Rig guide | `docs/rig_usage.md` |
| Build/import steps | `docs/build_and_import_instructions.md`, `tools/build_linux.sh` |
| Remaining issues | `docs/known_issues.md` |
| Videos | `presentation/turntable.mp4`, `motion_showcase.mp4`, `face_performance.mp4` |
| Performance logs | `build/Linux/performance/` |

## What was authored

* Mesh started from script-generated lofts, ellipsoids and boxes; no third-party
  body, head, skeleton, skin or motion was used.
* Deformation skeleton: 80 bones, one root (`root`), connected hierarchy,
  five articulated fingers per hand, twist/deformation bones, face bones and
  prop sockets.
* Animator control rig: 16 controls (`Operative_Controls`) with IK hands/feet,
  elbow/knee poles, torso/head/look, finger and face controls; IK/FK influence
  properties and a bake script.
* 96 Blender actions matching `required_animations.csv` one-to-one at 30 FPS,
  plus paired `_Face` actions carrying shape-key performance.
* Facial rig: 26 shape keys and equivalent face bones for eyes, lids, brows,
  cheek, jaw, lips and tongue; documented eight-shape viseme scheme.
* Materials: eight slots including a separate team-accent variant material in
  Unreal; nine procedural 512×512 image textures.
* LOD0/1/2: 7,514 / 5,742 / 4,912 triangles (limits 80k / 40k / 20k).
* Unreal showcase: room with floor, ramp, steps, movable targets and prop
  station; five camera views; full 96-clip browser; console commands; state
  trace; instance-count toggle; facial/viseme controls; speech playback.

## Run the packaged showcase

```bash
cd build/Linux
./MorphRig.sh                     # uses Vulkan SM6; standalone, no editor
./MorphRig.sh -ExecCmds=morph.demo
```

Keyboard controls (also printed on the in-app HUD):

* `W/S/A/D` locomotion, `Shift` run intent, `Space` jump, `Q/E` turns
* `1/2/3` blade slashes, `F` emitter shot, `R` reload, `C` cast, `G` deploy
* `V` interrupt channel / cancel charge, `B` charge, `H` hit, `K` death, `P` speech
* `F1` third-person, `F2` front, `F3` side, `F4` top-down, `F5` face close-up
* `L` LOD, `T` team accent, `I` 1↔10 instances, `Tab` animation browser,
  `Enter` deterministic demo, `Esc` reset

Console commands: `morph.clip <id>`, `morph.view 0..4`, `morph.lod 0..2`,
`morph.team 0/1`, `morph.instances 1..10`, `morph.rate 0.5..1.5`,
`morph.face <shape> 0..1`, `morph.facepreset 0..5`, `morph.channelstop`,
`morph.demo`, `morph.browser`, `morph.reset`, `morph.list`.

## Rebuild

`tools/build_linux.sh` rebuilds the Blender asset, exports FBX, imports into
Unreal and produces the packaged client. See
`docs/build_and_import_instructions.md` for the exact environment commands.

## Verification performed

* Re-imported `export/Operative.fbx` into Blender: 80 bones, 8 materials,
  27 morph targets, 192 takes (96 body + 96 paired facial).
* Headless Unreal import: 96 AnimSequences, 26 morph targets on the mesh and
  on both LOD assets, mesh bounds 182.8 cm, 3 LOD asset variants.
* Packaged Linux client run in `-nullrhi`: mesh found, all 96 clips loaded,
  25-step deterministic demo completed and wrote its trace.
* Packaged client run with Vulkan SM6 at 1920×1080: frame-time logs captured;
  see `build/Linux/performance/performance_summary.json` (60 FPS not reached).
