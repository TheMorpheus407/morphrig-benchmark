# MorphRig · Operative

An original, 1.80 m cybernetic field operative with an articulated organic face, right forearm emitter, attached forearm blade, removable cell and deployable beacon. The Blender file is the editable production source. The Linux client runs the same asset in an Unreal inspection room.

![The Operative on the studio turntable](presentation/operative.jpg)

## Run the showcase

From this folder on the supplied NixOS host, run the launcher below. It starts the packaged client through the installed Unreal FHS wrapper. The Unreal Editor is a separate entry point for inspecting the project.

```sh
./tools/run_showcase.sh -windowed -ResX=1920 -ResY=1080
```

A GPU-capable desktop presents directly in the Unreal window. On the isolated X11 virtual display, the launcher opens a local viewer for the packaged client’s RTX-rendered viewport and forwards keys and clicks. The viewer uses Python, Tk and Pillow. Use `--native-window` or `--virtual-display` to select either path explicitly.

Press **H** to open the control reference. Press **Tab**, type `reload` and press **Enter** to inspect the cell handoff. **Backspace** returns to interactive control. For a combined-state demonstration, start moving, fire a three-shot burst with **B**, or press **P** to run the scripted sequence.

| Control | Operation |
|---|---|
| WASD · Shift · Ctrl | Walk in room axes, run, forward sprint |
| Q / E · arrow keys · right mouse | Rotate facing independently, adjust aim, toggle aim |
| [ / ] · Shift + [ / ] | Left or right 90° turn, moving 180° pivot |
| 1 / 2 / 3 / 4 / 5 | Front, side, tactical, facial close-up, third person |
| Space · Z + direction · X | Jump, dash, blink |
| J · B · K · R | Single shot, burst, next blade combo strike, reload |
| F · G | Directional cast, beacon placement |
| C · U · V | Start or finish channel, Uplink, charge |
| I | Interrupt a channel or cancel an Uplink or charge at the current phase |
| Y · O · F7 · F8 | Directional hit, stun/recover, sleep/wake, knockup |
| F9 / F10 · Delete / Shift + Delete | Matching knockdown/getup, front/back death and respawn |
| F5 · F6 | Wounded stance, cycle movement and ability conditions |
| T · L · N · F3 · F4 | Change team and mark, detail level, one/ten actors, normal shading, skeleton overlay |
| M · P · − / = | Move targets, run state sequence, slow or speed up action playback |
| Apostrophe · Face tab | Play the voiced performance, inspect visemes and asymmetric controls |
| Tab · Page Up / Down · Enter | Search the active library, page through results, play the first match |
| Backspace · H | Reset character, toggle controls |

The **Clips** tab contains 85 motions and 11 held poses. The **Face** tab exercises speech shapes, eyelids, brows, mouth corners, gaze and expression presets. The **Setup** tab provides display options. Use the gallery to inspect any single action and the normal controls to test its interactions.

## Deliverables

| Deliverable | Location |
|---|---|
| Editable production source and embedded rig tools | [Operative.blend](source/Operative.blend) |
| Original body, face, rig, motion and atlas generators | [source/generators](source/generators/) |
| Editable texture atlas and named UV chart layout | [source/textures](source/textures/) |
| Voice, transcript, phoneme alignment and sampled morph weights | [source/audio](source/audio/) |
| Skinned deformation mesh, two lower LODs, textures and 96 separately baked FBXs | [export](export/) |
| Native Unreal project, authored room and imported assets | [MorphRig.uproject](unreal/MorphRig.uproject) · [Content](unreal/Content/) · [Source](unreal/Source/) · [Config](unreal/Config/) |
| Standalone x86-64 client | [Linux package](build/Linux/) |
| Studio turntable, motion overview and synchronized facial performance | [Turntable](presentation/turntable.mp4) · [Motion showcase](presentation/motion_showcase.mp4) · [Facial performance](presentation/face_performance.mp4) |
| Rig, deformation studies and facial performance | [Rig usage](docs/rig_usage.md) · [Motion and face guide](docs/motion_and_face.md) · [Study sheet](docs/rig_studies.jpg) · [Facial performance](docs/facial_performance.md) |
| Bones and attachments, clip inventory and runtime transitions | [Skeleton](docs/skeleton_and_sockets.json) · [Animation manifest](docs/animation_manifest.json) · [State contract](docs/animation_state_contract.md) |
| Asset statistics and validation | [Material and LOD report](docs/material_and_lod_report.json) · [Geometry audit](docs/geometry_verification.json) · [Source verification](docs/source_verification.json) · [Motion measurements](docs/motion_validation.json) · [Unreal import report](docs/unreal_import_report.json) |
| Build details, dependencies and observed limitations | [Build and import](docs/build_and_import_instructions.md) · [Third-party manifest](docs/THIRD_PARTY_ASSETS.csv) · [Known issues](docs/known_issues.md) |

## Reproduce the source

All character surfaces, UV charts, PBR finishes, speech timing, control shapes and animation curves were produced procedurally for this assignment. The editable score uses poses, two-link limb solves, planted-foot timing and explicit prop contact targets. Independent per-channel keys remain editable after generation. The studio films use the production LOD0 and the same named actions. The motion overview ends with a 16-second HUD-inclusive excerpt from the packaged Unreal state sequence.

Open the blend in Blender 5.1.1. Load a clip with the MorphRig sidebar and press Space. **Reset to neutral** returns to the ground-origin A-pose. The rig guide covers IK/FK matching, the face controls and rebaking an edited action. To regenerate from the delivered procedural sources, run these commands from this folder. The first command replaces the working blend.

```sh
blender -b --factory-startup --python-exit-code 1 -P tools/create_source.py
blender -b source/Operative.blend --python-exit-code 1 -P tools/export_and_bake.py
blender -b source/Operative.blend --python-exit-code 1 -P tools/check_source.py
./tools/build_linux.sh all
```

The supplied host descriptor is included at `tools/reference_environment.json`. For a different prepared installation set `MORPH_ENVIRONMENT` to another descriptor, or set `UE_WRAPPER` to its FHS wrapper.

Studio frames can be rendered with `tools/render_studio.py` and assembled with `tools/encode_films.py`. The painters and compositor use Python, NumPy, Pillow, fontconfig, DejaVu fonts and FFmpeg. The source uses Blender metres, −Y forward and +Z up. FBX files contain centimetres, with one independent ground root. In Unreal, mesh-local +Y is forward and the character component rotates −90° about Z to face actor +X. All scale factors in the imported asset and actor are one.

## Verification

On the prepared RTX 5090 Linux host, the standalone client rendered at 1920×1080 using Vulkan SM6, 100% screen percentage, TAA and disabled VSync. Each instance count received four seconds of warm-up followed by eight seconds of sampling. The offscreen benchmark drew the real scene with the GPU. One character averaged 8.095 ms per frame (123.54 FPS). Ten simultaneously animated characters averaged 10.140 ms per frame (98.62 FPS). Their 95th-percentile frame times were 12.471 ms and 16.504 ms, respectively. [Settings and measured percentiles](docs/verification/performance.json) · [One-character raw samples](docs/verification/frametimes_1.csv) · [Ten-character raw samples](docs/verification/frametimes_10.csv)

The packaged HUD selected all 96 entries in inventory order using keyboard search. The desktop input check exercised held movement, corrected search text, speech, aim and facial controls. It measured 24 local display updates per second at 1152×648. [Browser check](docs/verification/browser_check.json) · [Desktop input check](docs/desktop_verification.json) · [Independent left blink](docs/verification/independent_blink.jpg) · [Ten Operatives](docs/verification/ten_operatives.jpg)

The deterministic sequence records clip changes, event crossings, action rate and capsule positions. A separate ground test traversed the 20° ramp and four 20 cm steps. [Terrain samples](docs/verification/terrain_samples.txt) [State trace](docs/verification/state_trace.txt) · [Front inspection](docs/verification/front.png) · [Tactical view](docs/verification/tactical.png) · [Speech close-up](docs/verification/speech.png)

### Recreate the motion film

Render the studio chapter and encode it into a scratch directory. The final command records 480 frames from the packaged showcase, then appends them to the studio chapter. The filmed client runs the normal state machine at a fixed 30 Hz. The other two films use the same studio render and encoding commands with `turntable` or `face_performance`.

```sh
blender -b source/Operative.blend --python-exit-code 1 -P tools/render_studio.py -- motion_showcase
python3 tools/encode_films.py motion_showcase --out .work/studio_cut
python3 tools/capture_runtime.py --record --studio-file .work/studio_cut/motion_showcase.mp4
```
