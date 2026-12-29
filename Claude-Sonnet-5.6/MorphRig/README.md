# MorphRig: Operative "Relay"

An original adult cyberpunk Operative, modelled, textured, rigged, skinned and animated for this project, with an
editable Blender asset and an Unreal Engine 5.8 showcase packaged for Linux x86-64.

Auburn undercut and ponytail, fitted dark suit, a bare organic left arm and a cybernetic right forearm and hand
with a wrist emitter, removable power cell and folding blade, a chest and back plate, one pauldron, knee and shin
armour, and a belt that carries a deployable beacon. Team A is cyan with a triangle, team B amber with a double
ring; the optional outline is solid for A and dashed for B.

## Run the showcase

```sh
build/Linux/MorphRig.sh -windowed -ResX=1920 -ResY=1080
# NixOS, through the Unreal runtime wrapper:
/path/to/ue-exec "$PWD/build/Linux/MorphRig.sh" -windowed -ResX=1920 -ResY=1080
```

`F8` plays the deterministic showcase sequence, `Tab` hides or shows the control panel, `H` shows the controls.

## Controls

| Group | Keys |
|---|---|
| Move | `W A S D`, `Shift` sprint (forward), `Ctrl` walk, `Space` jump, `Q` dash, `E` blink, `\` lock facing |
| Aim | hold right mouse: face and aim at the cursor while moving. Left mouse: shoot; drag a red target to move it (wheel changes its depth) |
| Combat | `1` melee combo, `2` shot, `3` burst, `R` reload, `4` cast forward, `5` cast ground, `6` cast self |
| Sustained | `F` channel start / finish, `C` charge start / release, `X` interrupt or cancel, `G` deploy beacon, `V` uplink / cancel |
| Reactions | `I K J L` hit front / back / left / right, `U` stun, `O` sleep, `;` knockback, `'` knock-up, `P` knockdown (`Shift`: from behind), `Z` death (`Shift`: from behind), `T` respawn, `Enter` reset |
| Restrictions | `B` root, `[` silence, `]` disarm, `/` stasis (fear, charm, taunt: Status tab) |
| Social | `7` greet, `8` victory, `9` defeat, `0` speech sample |
| Camera | `F1` orbit, `F2` front, `F3` side, `F4` top-down, `F5` face, `F6` hands; middle drag or arrows orbit, wheel zooms |
| View | `Y` team, `N` outline, `M` textured / clay / normals / wireframe, `F7` skeleton and sockets, `,` `.` LOD, `-` `=` action rate |
| Demo | `F8` showcase, `Esc` stop a running script, `F10` one / ten instances |

The panel has the same actions as buttons and adds: eight direction treadmill with walk / run / sprint, idle
variants, start / stop / turn / pivot, drop from height (fall and heavy landing), every expression, viseme, eye
and individual face shape, aim sliders (-60..60 yaw, -35..35 pitch), action rate 0.5x..1.5x, places (viewer pad,
prop station, ramp, steps), the self-test, the performance sample and a **searchable browser of all 96 entries**
(Browser tab: type a name, `loop`, `pose`, `upper_body` ...; `previous` / `next` step through them).

The HUD shows state, clip, time, frame, rate, speed, direction, aim, LOD and frame time, a marker timeline with
the playhead, and the latest events.

## The asset in numbers

| | |
|---|---|
| Height | 180 cm (hair to 181.7 cm), ground origin between the feet |
| Triangles LOD0 / LOD1 / LOD2 | 31,264 / 16,340 / 9,988 (limits 80k / 40k / 20k) |
| Material slots | 7 for character and equipped props (limit 8) |
| Textures | 21 maps, largest 2048 px, about 46 MiB with mips |
| UVs | every island has its own texture space (mirrored eyelashes share); all LODs use one layout |
| Skeleton | 77 bones (76 skinned), one root, at most 5 influences per vertex (limit 8) |
| Face | 36 morph targets, jaw and eye bones, 14 visemes, neutral + 6 expression presets |
| Animation | 96 named entries (85 motion, 11 poses), 30 fps, plus a speech clip of 15.1 s |
| LOD switching | LOD1 from about 7 m, LOD2 from about 20 m (the top-down view uses LOD2) |

Full details: `docs/material_and_lod_report.json`, `docs/skeleton_and_sockets.json`, `docs/animation_manifest.json`.

## Where the deliverables are

| Deliverable | Location |
|---|---|
| Blender asset | `source/Operative.blend` (control rig, 96 control actions, 96 baked actions, deformation tests) |
| Textures | `source/textures/`, copies in `export/textures/` |
| Speech | `source/audio/dialogue.wav`, `.txt`, `dialogue_alignment.json` |
| Generators | `source/generators/` |
| Exports | `export/Operative.fbx` (+ LOD1, LOD2), `export/SM_Beacon.fbx`, `export/animations/` |
| Unreal project | `unreal/MorphRig.uproject`, `unreal/Content`, `unreal/Source`, `unreal/Config` |
| Packaged client | `build/Linux/` |
| Documents | `docs/rig_usage.md`, `animation_state_contract.md`, `animation_manifest.json`, `skeleton_and_sockets.json`, `material_and_lod_report.json`, `THIRD_PARTY_ASSETS.csv`, `build_and_import_instructions.md`, `known_issues.md` |
| Verification records | `docs/verification/` (self-test, input test, showcase trace, animation checks), `docs/performance/` |
| Tools | `tools/export_and_bake.py`, `build_linux.sh`, `ue_import.py`, `make_videos.sh`, `make_dialogue.sh`, checkers |
| Videos | `presentation/turntable.mp4`, `motion_showcase.mp4`, `face_performance.mp4` |

## Performance

1920x1080, no frame generation, off screen, on a shared Ryzen 9 9950X / RTX 5090 that was never idle. Average rate:

| Host load | 1 instance | 10 instances |
|---|---|---|
| 29 to 38 | 215 fps | 206 fps |
| 59 to 69 (delivered package) | 87 fps | 82 fps |
| about 100 to 112 | 67 fps | 59.5 fps |

GPU time stayed at 2 to 5 ms; the differences are CPU contention. Percentiles, slow frames and frame logs:
`docs/performance/`.

## How it was made

Everything that defines the character was **produced procedurally by the scripts in this repository**; nothing was
modelled or posed by hand in a viewport, and no third-party body, head, rig, motion capture or stock animation is
used. Meshes, UVs, textures, skin weights, shape keys, the control rig and all animation are generated in Blender
by `source/generators/`; animations are authored there as key poses, contact plans and events, solved on the
control rig with IK and baked to the export skeleton. The delivered `.blend` contains the finished, editable
result; you do not need to run the generators to use it. The speech is synthesised locally with a public
text-to-speech voice (see `docs/THIRD_PARTY_ASSETS.csv`).

## Checking it

```sh
build/Linux/MorphRig.sh -RenderOffScreen -benchmark -fps=60 -MorphTest -MorphExit       # behaviour self-test
build/Linux/MorphRig.sh -RenderOffScreen -benchmark -fps=60 -MorphInputTest -MorphExit  # keys, mouse, panel
blender -b source/Operative.blend -P tools/validate_animations.py                        # slip, seams, floor
blender -b source/Operative.blend -P tools/check_penetration.py                          # hands vs head, torso, legs
blender -b source/Operative.blend -P tools/check_inventory.py -- ../required_animations.csv
```

The limits and remaining defects are listed in `docs/known_issues.md`.
