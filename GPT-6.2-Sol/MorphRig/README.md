# MorphRig / Tessera

Tessera is a 1.80 m cyberpunk Operative with a ceramic-plated emitter arm, a forearm blade, a removable emitter cell and a deployable beacon. The fitted suit, organic arm and unmasked face are weighted to one deformation skeleton. Lagoon and Signal Amber share geometry and use different team markings.

## Start the showcase

From the `MorphRig` directory, launch the packaged Linux client. The launcher uses the prepared Unreal FHS wrapper on the supplied NixOS host.

```bash
./build/Linux/Launch.sh -windowed -ResX=1920 -ResY=1080
```

For a framebuffer-only run on the reference host's virtual X11 display, use `./build/Linux/Launch.sh -MorphSmoke -MorphShots -RenderOffscreen -ForceRes -ResX=1920 -ResY=1080`. Windowed interaction remains unverified on that virtual display. [Build and import instructions](docs/build_and_import_instructions.md)

**F1** opens the on-screen help. **Tab** opens the searchable animation browser. Type part of a name, move with the arrow keys and press **Enter** to load the selected entry. Press **F9** for the deterministic sequence or **F10** to reset.

| Controls | Behavior |
| --- | --- |
| W A S D, M | Move on the room plane while aiming independently. Cycle walk, run and sprint. |
| Left click, U, J L I K | Move the aim target. Toggle aim and adjust yaw or pitch. |
| Space, Q, B | Jump, dash and blink. Hold a cardinal movement direction for a corresponding dash. |
| F, Shift+F, R | Wrist-emitter single fire, burst and cell reload. |
| 1–3, 4–6, 7 | Melee chain entries, directional/ground/self casts and beacon deployment. |
| E, C, 8, X | Start or finish channel, charge and Uplink. Interrupt the current sustained action. |
| H, N, P | Hit reaction, stun/recover and sleep/wake. |
| T, Shift+T, Y, Shift+Y | Front/back knockdown and recovery, knockup and knockback. |
| G, Shift+G, V, Z, O | Death/respawn, back-impact death, wounded stance and left/right turns. Hold Shift to pivot. |
| 9, 0, [, ], F12 | Toggle root, stasis, silence and disarm. Cycle attention tests. |
| − and = | Adjust action rate between 0.5× and 1.5×. |
| F2, F3, F4, F5 | Cycle cameras, switch team, force LOD and toggle one/ten Operatives. |
| F6, F7 | Skeleton overlay and normal inspection. |
| F8, F11 | Face control panel and synchronized speech. Select a control with Up/Down and Enter. Set its strength with Left/Right. |

## Production files

| Deliverable | Location |
| --- | --- |
| Editable Blender source, texture maps and authoring generators | [Operative.blend](source/Operative.blend), [textures](source/textures/), [generators](source/generators/) |
| Speech source | [WAV](source/audio/dialogue.wav), [transcript](source/audio/dialogue.txt), [phoneme, gesture and frame alignment](source/audio/dialogue_alignment.json) |
| Interchange | [Skeletal mesh](export/Operative.fbx), [LOD1](export/Operative_LOD1.fbx), [LOD2](export/Operative_LOD2.fbx), [cell](export/Cell.fbx), [beacon](export/Beacon.fbx), [baked animations](export/animations/), [face samples](export/face/), [textures](export/textures/) |
| Unreal source and Linux package | [MorphRig.uproject](unreal/MorphRig.uproject), [launcher](build/Linux/Launch.sh), [package](build/Linux/) |
| Animator and integration documentation | [Rig usage](docs/rig_usage.md), [face and dialogue](docs/face_and_dialogue.md), [skeleton and sockets](docs/skeleton_and_sockets.json), [animation manifest](docs/animation_manifest.json), [state contract](docs/animation_state_contract.md) |
| Geometry, attribution and verification | [Material and LOD report](docs/material_and_lod_report.json), [third-party manifest](docs/THIRD_PARTY_ASSETS.csv), [animation validation](docs/animation_validation.md), [Unreal import report](docs/unreal_import_report.json), [known issues](docs/known_issues.md) |
| Standalone validation | [RTX 5090 benchmark](docs/verification/benchmark.json), [one-instance frame times](docs/verification/frame_times_1.csv), [ten-instance frame times](docs/verification/frame_times_10.csv), [showcase trace](docs/verification/demonstration_trace.csv), [runtime captures](docs/verification/) |
| Reproduction | [Build and import instructions](docs/build_and_import_instructions.md), [Blender export and bake](tools/export_and_bake.py), [Unreal import](tools/import_unreal.py), [Linux build](tools/build_linux.sh) |
| Presentation | [Full-body turntable](presentation/turntable.mp4), [motion showcase](presentation/motion_showcase.mp4), [spoken performance](presentation/face_performance.mp4) |

All character meshes, costumes, props, textures, fitted rigging and motion were authored for this assignment. The source was produced procedurally with hand-authored profiles, pose targets, timing and surface artwork. Meshes, weights, controls and curves are editable in Blender. The videos render the delivered LOD0 geometry and rig directly.
