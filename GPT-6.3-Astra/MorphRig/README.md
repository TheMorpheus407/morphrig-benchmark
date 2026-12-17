# MorphRig · Operative

An original 1.80 m cyberpunk runner with a short armored shell, a flexible back cable, an organic left arm and a cybernetic right forearm. The two team colors share the same rig and change the insignia in the studio.

![The packaged Linux client, front camera](docs/validation/front.jpg)

## Start the showcase

On the prepared NixOS machine, open a terminal in this directory and run the following command.

```bash
./tools/build_linux.sh run
```

This launches the packaged Linux x86-64 client at 1920 × 1080 through the supplied FHS wrapper. The client runs independently of the editor. The wrapper location can be overridden with `UE_EXEC`.

| To inspect | Controls |
| --- | --- |
| The full demonstration | **F4** starts the scripted session. **F12** resets. **F1** displays the keyboard guide. |
| A specific clip | **F2**, type part of a name, choose a row, press **Enter**. Try `reload`, `deploy`, `getup` and `aim`. Click the transport to scrub. |
| Facial performance | **I** plays the line with audio. **F3** opens the 42 facial examples. **5** frames the face. |
| Camera and scene | **1–7** select cameras. Right-drag or scroll to adjust. **6** gives the 55° gameplay view. |
| Moving aim | **WASD** travels, **Shift** runs, **Ctrl+W** sprints, **Q/E** turn. Use **T** for target tracking or arrow keys for the aim grid. **G** tests the burst, **H** layers a hit. |
| Chained states | **O**, **P** and **U** enter channel, charge and Uplink. **Backspace** interrupts and **Enter** completes. **K** triggers death and **L** respawns after the hold. |
| Inspection | **F5** cycles surface diagnostics, **F6** changes team, **F7** changes population, **F8** changes LOD and **F9** shows bones. **[** and **]** change playback rate. |

The [full input map](docs/showcase.md) includes movement restrictions, targets, abilities, knockdown, social gestures and automation arguments. [The controller contract](docs/animation_state_contract.md) describes priorities, layers and grounding.

## Watch the asset

| Video | Contents |
| --- | --- |
| [Turntable](presentation/turntable.mp4) | A continuous 7.60-second orbit with relaxed breathing |
| [Motion showcase](presentation/motion_showcase.mp4) | 40.13 seconds of labeled takes, including locomotion, interactions and floor recovery |
| [Face performance](presentation/face_performance.mp4) | The 13.73-second original English performance with timed speech and hand gestures |

All three use the delivered LOD0 mesh and its baked actions in Blender under studio lighting. For interactive Unreal output see [speech](docs/validation/speech.jpg), [the browser](docs/validation/runs.jpg), [ten instances](docs/validation/group.jpg) and [the tactical camera](docs/validation/top.jpg).

## Edit and build

* Open [Operative.blend](source/Operative.blend) in Blender 5.1.1. The Motion sidebar is registered by running the embedded `pose_tools.py` text. [Rig usage](docs/rig_usage.md) covers controls, switching, reset and baking. [Motion authoring](docs/motion.md) explains the pose score and measured contact tests.
* [The facial guide](docs/face.md) maps the 20 facial bones, expressions and speech shapes to [the WAV](source/audio/dialogue.wav), [transcript](source/audio/dialogue.txt) and [alignment](source/audio/dialogue_alignment.json).
* The generators in `source/generators` build original geometry, skin weights, skeleton, motion scores and materials from primitives, mathematical profiles and authored keys. The voice uses local eSpeak NG. The [credits](docs/THIRD_PARTY_ASSETS.csv) identify supporting resources. No stock character, motion capture or third-party motion clips were used.
* [Operative.fbx](export/Operative.fbx), its two LOD siblings, `export/animations`, `export/controls` and `export/textures` contain the portable data. Texture sources are in `source/textures`. The [catalog](docs/animation_manifest.json) maps 85 motions and 11 poses one-to-one. The [skeleton and socket table](docs/skeleton_and_sockets.json) records units and axes.
* [MorphRig.uproject](unreal/MorphRig.uproject) uses native C++ in `unreal/Source`, imported assets in `unreal/Content` and startup settings in `unreal/Config`. The studio builds the stage on the engine Entry map at runtime. Use **Play** to enter it. The standalone client starts at `build/Linux/MorphRig.sh` through the wrapper.
* Follow [build and import instructions](docs/build_and_import_instructions.md) to regenerate, reimport or republish a single take. Run `python3 tools/verify_delivery.py` for the file and test-receipt checks.

## Measured results

The [geometry report](docs/material_and_lod_report.json) covers the character and equipped props together. LOD0, LOD1 and LOD2 have **56,470**, **38,600** and **19,099** triangles respectively. The mesh uses five material slots, 88 exported bones including 85 with weights, and up to six influences per vertex.

The [Blender scan](docs/validation/blender.txt) and [cooked sequence scan](docs/validation/motion_check.log) cover all 3,254 samples. The [demo trace](docs/validation/demonstration.log) includes moving aim, interruption, rate changes, death during jump and cast, and both respawns. The 60 FPS target was missed in the windowed benchmark. It averaged **8.33 FPS for one unit** and **9.11 FPS for ten** on this shared host. See [measurements and options](docs/performance.md) and [known issues](docs/known_issues.md).

The final packaged-client checks also covered the [20° ramp](docs/validation/slope.jpg), [20 cm steps](docs/validation/steps.jpg), [alternate team and skeleton](docs/validation/skeleton.jpg), [LOD1](docs/validation/lod1.jpg), [LOD2](docs/validation/lod2.jpg) and [normal display](docs/validation/normals.jpg).
