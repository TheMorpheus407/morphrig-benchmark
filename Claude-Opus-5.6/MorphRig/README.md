# MORPHRIG Operative

An original cyberpunk character: modelled, textured, rigged and animated in Blender, running in Unreal Engine 5 as a standalone Linux showcase.
Everything about the character is made for this project. No stock body, motion capture or marketplace asset is used.

## Start

```
build/Linux/MorphRig.sh
```

On NixOS, start it through the Unreal runtime wrapper: `ue-exec build/Linux/MorphRig.sh`. A Vulkan GPU with Shader Model 6 is required.

* The left panel reaches every state: **CONTROL**, **CLIPS** (searchable browser for all 96 animations), **FACE**, **VIEW**, **KEYS**.
* The right panel shows state, clip, time, speed, markers and the event trace.
* `F10` runs the deterministic showcase, `F12` resets the character, `F1` shows all keys.

## Controls

| Keys | Action |
|---|---|
| `W A S D`, `Shift`, `C` | travel, sprint, walk or run |
| `F`, `Q` `E` | lock facing, turn it |
| Right mouse drag, wheel | orbit, zoom |
| `Space`, `X`, `Z` | jump, dash, blink |
| Left mouse or `G`, `B`, `R` | fire, burst, reload |
| `V` | blade; press again in the combo window |
| `T`, `Tab`, arrows | aim, next target, aim by hand |
| `1` `2` `3` | directional, ground and self cast |
| `4` | channel, again to finish |
| `5` hold, `6` | charge and release, cancel |
| `7`, `8`, `9` | deploy beacon, uplink, interrupt anything |
| `H` `J` `K` `L` | hit from front, back, left, right |
| `Y` `U` `I` `O` | stun, sleep, knockback, knock-up |
| `P`, `[` | knockdown by a front or back hit |
| `Backspace` | death, then respawn |
| `M`, `N`, `-` | speech sample, skeleton, panel on/off |
| `F2`…`F7` | cameras: close, side, front, top-down, face, turntable |
| `F8`, `F9`, `F11` | LOD, team, 1 or 10 Operatives |

Moving interrupts a channel or uplink. The remaining rules are in [`docs/animation_state_contract.md`](docs/animation_state_contract.md).

## Where things are

| Path | Content |
|---|---|
| `source/Operative.blend` | Editable asset: 3 LODs, control rig, 96 editable actions and their baked versions, face, sockets |
| `source/textures/`, `source/audio/` | Painted textures; speech, transcript, word and phoneme timing |
| `source/generators/` | Python that authored mesh, textures, rig and clips. The asset was produced procedurally with these files, nothing was sculpted or keyed by hand in the viewport |
| `export/` | `Operative.fbx` with LOD and prop files, one FBX per clip, textures |
| `unreal/` | Project with content, C++ source and config |
| `build/Linux/` | Packaged client |
| `docs/` | Rig guide, state contract, manifests, build instructions, reports, known issues |
| `tools/` | Export, import, packaging, video capture, source regeneration |
| `presentation/` | `turntable.mp4`, `motion_showcase.mp4`, `face_performance.mp4`, all recorded from the packaged client |

Extra files beyond the requested layout: `docs/face_map.json` (face channels, viseme and expression values), `docs/performance/` (frame-time logs), `docs/self_test_report.txt` and `docs/showcase_trace.txt`.

## Change and rebuild

See [`docs/rig_usage.md`](docs/rig_usage.md) for animating and [`docs/build_and_import_instructions.md`](docs/build_and_import_instructions.md) for exporting, importing and packaging.
