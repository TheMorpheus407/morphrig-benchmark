# Import, build and run

The source project is `unreal/MorphRig.uproject`. Its startup map is `/Game/Laboratory`. The authored assets live under `/Game/Operative`. The editor can open the saved map and inspect all three skeletal LODs, sockets, morph targets, materials and animation sequences. Play in Editor spawns the interactive room's operative and inspector.

## Rebuild on the supplied host

Run the following from the MorphRig folder. The scripts read the prepared wrapper from the copy of the supplied environment file at `tools/reference_environment.json`. Set UE_WRAPPER to the local wrapper path when moving the project. UE 5.8.3 and its bundled C++ toolchain are used for native editor and game builds.

```bash
tools/build_linux.sh all
```

The three individual phases are `editor`, `import` and `package`. The first compiles the project's native editor module. The second runs the saved Python importer in the editor commandlet. It reads the FBX mesh, both simplified meshes, each named clip, source audio and the three exported textures. It imports FBX at unit scale, adds mesh sockets and editor sync markers, builds the PBR graphs and saves a native level with collision, camera test positions and light sources. When the level already exists it preserves the saved scene edits. The audio performance also has a per-frame facial score in Content/MotionData for runtime evaluation.

The last phase explicitly builds the standalone client target and runs BuildCookRun to cook, stage and archive it. Native modules and packaged content use standard cross-platform Unreal APIs. The FHS wrapper supplies the dynamic runtime required by this NixOS host. All intermediate build, DDC and user-profile data for the build tools are directed into the working tree. The editor assembly, cooker command and archived output are separately inspectable.

After an FBX clip edit, the importer accepts `MORPH_REIMPORT_CLIPS=reload,deploy tools/build_linux.sh import`. This loads the remaining imported sequences and revalidates their lengths. The normal build imports all clips.

## Launch

```bash
./tools/run_showcase.sh -windowed -ResX=1920 -ResY=1080
```

On a desktop with a Vulkan presentation surface, the launcher opens the normal Unreal window. On the supplied virtual X11 display it launches the local viewport viewer. The packaged client renders on Vulkan, handles input, runs the animation and plays audio. Tk and Pillow present its image and forward keys and clicks locally. The viewer has a 30 Hz image-update ceiling. Pass --native-window or --virtual-display to select explicitly.

Click **Controls** or press **H** for key bindings. **Clips** exposes the full set through search, paging and click-to-play. **Face** provides asymmetric and viseme controls and expression presets. **Setup** changes camera, team mark, LOD, textured/normal shading, bone overlay, actor count, target motion and speech. The character resets with Backspace. Interaction does not require the editor.

The project editor module derives the reimport source folder from the project directory. Native source links point into the delivered export and audio folders, including the separate FBX for each skeletal LOD. The same relative layout can move between machines.

| Control | Operation |
| --- | --- |
| WASD, Shift, Ctrl | Move in room axes, run, forward sprint |
| Q / E, arrows, right mouse | Rotate facing, adjust aim, toggle aim |
| [ / ], Shift + [ / ] | Turn 90 degrees, pivot 180 degrees |
| Space, Z + movement direction, X | Jump, root-motion dash, blink |
| J, B, K | Single shot, three-shot burst, next melee strike |
| R, F, G | Reload, directional cast, deploy beacon |
| C, U, V | Start or finish channel, Uplink or charge |
| I | Interrupt the current channel or cancel Uplink/charge |
| Y, O | Directional hit, stun/recover |
| F7, F8, F9, F10 | Sleep/wake, knockup, front knockdown/getup, back knockdown/getup |
| Delete, Shift + Delete | Front/back death. Delete again to respawn |
| F5, F6 | Wounded stance, cycle control conditions |
| 1, 2, 3, 4, 5 | Front, profile, tactical, face and third-person camera |
| T, L, N, F3, F4 | Team mark, LOD, one/ten actors, normals, skeleton |
| M, P, apostrophe | Move targets, run the combined state sequence, play speech |
| Minus / equals | Decrease/increase action rate in 0.25 increments |
| Tab, Enter, Escape | Search clip/face controls, select first match, leave search |
| Backspace, H | Reset actor and return to interaction, show/hide bindings |

For unattended verification append `-MorphTrace` or `-MorphBenchmark` to the launch command. Use the second option at 1920×1080 with VSync disabled. It writes one- and ten-instance frame times in the runtime Saved directory. `-userdir=/absolute/path/inside/project` selects a dedicated verification directory. The optional `-RenderOffscreen` flag preserves the Vulkan renderer on the prepared headless display.

## Reproduce the verification media

From this directory, `tools/verify_linux.sh all` runs the packaged client for stills, a state trace, two terrain passes and both frame-time samples. Use `Capture`, `Trace`, `GroundTest` or `Benchmark` for one pass. It saves outputs in `docs/verification/`. The benchmark runs uncapped. The image and trace checks cap their render rate at 60 FPS. For the 16-second state-sequence movie use a fresh capture directory.

```bash
source tools/ue_env.sh
ue "$MORPH_DIR/build/Linux/MorphRig.sh" -RenderOffscreen -ResX=1920 -ResY=1080 -ForceRes \
    "-MorphFilm=$UE_WORK/film-frames" "-userdir=$UE_WORK/film"
```

The client renders the HUD and the evaluated skeletal mesh in its native viewport and writes 480 numbered PNGs at fixed 30 Hz. `-MorphFilmFrames=360` selects a shorter frame count. A separate diagnostic route, `-MorphGroundTest`, walks across the ramp and steps and logs capsule elevation and toe-to-floor samples.

From the delivery root, run `python3 tools/check_browser.py` to select all 96 named clips through the packaged HUD, check their reported states in order, and record the left-blink and ten-actor inspection frames.
