# Motion Studio

From the MorphRig directory on the supplied NixOS machine, run `tools/build_linux.sh run`. The launcher starts the packaged Vulkan client in a 1920 × 1080 window. It runs without opening the editor. It accepts regular Unreal launch arguments. The equivalent direct command is `/home/morpheus/UnrealEngine/bin/ue-exec ./build/Linux/MorphRig.sh -windowed -ResX=1920 -ResY=1080`.

## Inspect the unit

Click a camera name, click a toolbar button or use its shortcut. F1 opens a keyboard reference. Esc closes a panel, then leaves preview or demo, then quits. F12 resets the unit and camera. Home is an alternate reset.

| Input | Result |
|---|---|
| 1 through 7 | Front, profile, close orbit, over the shoulder, face, 55° overhead, wide room |
| Hold right mouse and drag, scroll wheel | Orbit and zoom |
| F2 | Open or close the clip library. Type a substring of the ID. Space inserts an underscore, Backspace removes a character, Delete clears the search. Use Up, Down, Page Up or Page Down and Enter, or click a row. |
| F3 | Open or close the face panel and frame the face. Click a control or use Up and Down. Adjust with Left and Right or drag the amount bar. Use Next Page for the other controls, Backspace to clear. |
| I | Play the spoken line with facial animation and body gestures. The face panel also has a Speech button. |
| F4 | Start or stop the scripted combined-state demonstration. |
| F5 | Cycle textured, world normal color and light gray material diagnostics |
| F6 | Change team accent and upper-left insignia between twin slashes and triangle |
| F7 | Toggle one or ten independently evaluated units. Wide view shows the formation. |
| F8 | Cycle automatic, LOD0, LOD1 and LOD2 |
| F9, F10 | Skeleton overlay, UI visibility. Face bones appear in camera 5. |
| [ and ] | Adjust rate by 0.25, bounded between 0.5× and 1.5× |
| / or Pause, End | Pause or resume, toggle repeat for one-shot previews |
| Playback strip | Click the time scale to pause at that sample. Replay restarts the take. The amber ticks mark events. Hover a tick for its label. |

The browser gives keyboard focus to search. Close it with F2 to return to movement controls. A single take plays in isolation, holds its end or loops. The Status display reads VIEWER during solo playback. Moving in live mode or resetting leaves the viewer. To watch a complete state sequence including handoffs and interruptions, use the live keys below.

## Exercise the controller

| Input | Result |
|---|---|
| WASD, Shift + WASD, Ctrl + W | Walk, run, sprint relative to body facing. Use two movement keys for diagonals. |
| Q and E | Steer facing independently |
| 8 and 9, Shift + 8 and 9 | Left and right turns, left and right pivots |
| Arrow keys, apostrophe | Adjust yaw and pitch, toggle centered aim |
| T, Alt + WASD, Alt + Q/E | Track target, move the calibration targets horizontally, lower or raise them |
| J, N, Y | Toggle combat idle, toggle wounded idle, cycle root / silence / disarm / stasis / fear / charm / taunt / normal |
| Space, Tab, B | Jump, dash in input direction, blink |
| F, G, M | Single, burst, next melee animation |
| R, V | Cell handoff and reload, deploy beacon |
| Z, X, C | Directional, ground and self casts |
| O, P, U | Begin channel, charge or uplink. Each sustains until a transition. |
| Enter, Backspace | Complete or cancel a sustained action. Enter wakes, clears stun or starts the matching getup. |
| H | Cycle directional hit overlays |
| Ctrl + 1 through 4 | Stun, sleep, knockback, knockup |
| Ctrl + 5 or 6 | Front or back knockdown |
| K or Shift + K, L | Front or back death, respawn after death settles |
| Ctrl + 7 through 9 | Greet, victory, defeat |

In chase view (4), the training lanes start 2.5 m forward of the spawn. Move about 2.35 m to the right for the ramp, left for the stairs. The ramp rises at 20° and each step rises 20 cm. The circular station on the right provides a contact reference for R and V. These actions also work away from the station.

## Reproducible checks

Use the following launch options with `tools/build_linux.sh run`. The packaged project writes logs and screenshots to `build/Linux/MorphRig/Saved/`.

| Option | Behavior |
|---|---|
| `-MorphDemo` | Drive the live controller through the cue sheet in Review.cpp, print transitions and markers, then quit |
| `-MorphTest` | Sample all frames through the cooked animation decompressor and print transform validity, range, loop seam and horizontal root displacement |
| `-MorphBench` | Six seconds of warmup plus ten seconds of frame intervals per population. Save frame_times.csv. |
| `-Take=run_fl -At=0.25 -StudioView=1 -MorphCapture` | Open a clip, pause at seconds, use the specified camera, write Studio.png and quit. Command-line camera numbers start at zero. |
| `-Browser`, `-Facial`, `-Group`, `-NoHUD` | Open library, open facial panel, show ten units, hide overlay |

## Rebuild the native player

From the project directory run `tools/build_linux.sh editor` to build the editor module. Run `tools/build_linux.sh client` for the native Linux target alone. After importing or changing assets, `tools/build_linux.sh package` builds both targets as needed, then runs the installed engine's AutomationTool to cook, stage and archive Linux Development. The project includes the imported content, so a client rebuild can start directly with the package command.

On this host the shared engine is mounted read-only. AutomationTool writes a staging flag under Engine/Intermediate/Build/BuildCookRun. The script redirects this scratch path to unreal/Saved/BuildCookRun for the build process using the available Nix bubblewrap tool. It puts the AutomationTool cook log in unreal/Saved/AutomationTool. The shared engine stays unchanged. UE_EXEC can override the location of the installed ue-exec wrapper.
