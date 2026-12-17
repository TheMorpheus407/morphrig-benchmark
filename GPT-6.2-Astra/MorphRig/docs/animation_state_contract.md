# Runtime animation contract

The Linux client and the editor use the same native controller. `ALabOperative` owns motion time, input, collision and state priority. `UMorphMotion` evaluates the imported animation sequences on the deformation skeleton. The map uses the project game mode and spawns this character at the player start.

## Playback and movement

- The actor faces Unreal +X. The FBX mesh faces +Y in asset space and uses a fixed -90° component yaw. The capsule has a 90 cm half-height and a 28 cm radius. Root is independent from pelvis.
- WASD supplies room-space movement. Q and E rotate facing independently. The controller resolves actual velocity into eight sectors in character space. Walk, run and forward sprint reference 150, 400 and 650 cm/s. Changing travel sector preserves normalized stride phase. Gait clock advances in proportion to actual speed. A brief crossfade smooths a sector change.
- Starting and braking use their dedicated actions. Brackets select an authored 90° turn. Shift and brackets select a 180° pivot. The turn transfers its final angle to the actor at completion. Space enters anticipation and takeoff. Vertical velocity selects apex, fall and landing strength.
- Dashes extract the translation between two samples of the selected root-motion sequence, rotate it to world space and sweep the capsule. The mixer restores the resting root translation in the rendered skeleton. A blink shifts the actor once at the teleport event.
- For walking and resting on graded surfaces the controller traces the floor below each ankle and filters elevation and normals. A two-bone solve adjusts each leg. The lower side sets pelvis compensation. Airborne, floor and full-body gestures use their authored contact poses.
- The browser plays a chosen clip in isolation. One-shots hold at the last sample for inspection. Loops wrap. Backspace exits the viewer and restores the character, props and controller.

## Layers and priorities

The lower body continues its travel while a single wrist shot, a burst or a directional release plays on the spine subtree. Arrow keys move the aim field within ±60° yaw and ±35° pitch. The mixer interpolates the four neighboring static poses. It applies the angular difference from center when a moving attack already supplies the base arm pose. Directional hit reactions add the difference between sampled and entry rotation above the spine. The runtime runs one full-body clock, one upper-body clock and one hit clock.

| Request | Entry and recovery |
| --- | --- |
| Melee, reload, deploy, ground or self cast | Acquire full body and suspend controller travel. Complete into ready. Cell and beacon use their authored prop-bone trajectories. The release marker fixes the beacon in world space as the character moves away. Reset or respawn restores it to the carrier. |
| Channel, charge, Uplink | Enter through start, continue in a looping hold. Repeat the family key for success or release. I interrupts or cancels. The exit blends from the currently displayed hold sample. |
| Stun, sleep | Override living actions, enter a sustained state, recover through the matching end. |
| Knockup, knockdown | Knockup enters helpless air and back knockdown on collision with the floor. A directional knockdown selects its matching prone loop. Recovery uses the corresponding getup. A floor state has priority over knockup, sleep and stun; sleep has priority over stun. Equal priority requests leave an active disable/recovery intact. |
| Death, respawn | Death preempts an action, including cast or jump, clears secondary layers and releases the current action owner. The front/back clip holds its matching end pose. Further death requests are ignored until respawn. |
| Root, silence, disarm, stasis | Root blocks translation. Silence suppresses emissions. Disarm suppresses wrist and blade attacks. Stasis freezes the current timeline. |
| Fear, charm, taunt | Reuse the travel or attention system. Fear moves away along current facing, charm approaches the target station, taunt turns to face it. |

## Events and diagnostics

Each active clock tracks the next manifest marker. It emits every crossed marker exactly once per pass, including multiple markers crossed in a frame. A loop starts a new pass. A transition retires the outgoing clock immediately. The visual crossfade samples its old pose without firing its markers. Animation sequences also contain the production sync-marker track for editor inspection. The Inspector shows the current track, elapsed source time, rate, last marker and time, movement speed and condition.

P runs a fixed sequence through moving burst, moving impact, directional cast, channel interruption, charge release, two playback rates, dash, Uplink cancellation, front/back floor states and interrupted deaths. The client logs the state and marker trace. The packaged command-line option `-MorphTrace` runs the sequence and exits at its end. `-MorphBenchmark` measures one instance, then ten independently animated instances, discarding four seconds of warm-up and sampling eight seconds at each count.

## Terrain measurements

The packaged terrain pass moves the character through both fixtures from x = −65 cm to beyond x = −385 cm. The 20° ramp reached a peak capsule rise of 85.08 cm. Four 20 cm risers reached 80.15 cm. Both routes reached the far landing. The toe-joint samples on the inclined section were 1.78 cm and 5.48 cm above its traced surface. Markers on the stair treads measured 7.90, 5.30 and 6.36 cm above the tread beneath the forward toe.

These readings use the toe bone at a foot-contact marker. The toe bone sits about 5 cm above the sole in the rest pose. Heel-first contact, toe roll and the transition onto a horizontal landing change its height. The ramp-to-landing sample reached 11.43 cm. The recorded samples characterize the two tested paths. Continuous sole-vertex clearance and arbitrary approach angles were outside this measurement. The individual trace rows are in [terrain_samples.txt](verification/terrain_samples.txt).
