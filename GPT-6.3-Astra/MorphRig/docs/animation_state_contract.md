# Operative animation contract

## Data flow

The level uses the engine's Entry map with AStudioMode as its default game mode. It builds the set and capsule at runtime. FStudio evaluates the imported UAnimSequence tracks in local bone space with Unreal's animation decompressor. It writes the resulting transforms to UPoseableMeshComponent. No Blueprint compile step, editor actor, streaming source or runtime animation cache is required.

The runtime catalog in Content/Catalog mirrors animation_manifest.json. Clip IDs resolve to /Game/Motion and expressions and individual facial controls resolve to /Game/Controls. The latter are static animation samples on the same skeleton. The head's descendants form the face mask. The spine subtree forms the upper-body mask. Facial adjustments interpolate only the selected region toward the control pose. Dialogue uses authored local transforms on body and face plus the imported sound wave. The audio starts with the take. Rate adjusts its pitch and transport speed together.

## Update order and authority

1. Input or the cue sheet requests state changes. Live mode arbitrates one full-body state, a directional action overlay and a hit overlay. Preview bypasses arbitration to inspect any named clip from its start. Pause and stasis freeze pose and transport.
2. Select locomotion relative to capsule facing. The forward start accelerates to travel. Braking decelerates after forward travel. Adjacent gaits carry normalized phase across changes. Left contact is phase zero and right contact is phase one half. Cyclic travel uses the controller's 150, 400 or 650 cm/s speed with playback and displacement multiplied by the same rate. Turns and pivots rotate the capsule with the authored step window.
3. For each active layer, advance a cursor in source seconds. Fire all crossed markers in order. A layer's integer marker index advances once per event and resets at wrap. Phase transfers skip markers up to the copied time. Scrubs update the cursor without emitting gameplay events. Fade snapshots, background units and interpolation samples cannot emit events. The live log uses the prefix MORPH.
4. Sample the full-body track. The four dashes transfer the change in sampled root translation to the capsule, then restore the reference root in the pose. Blink uses a single event and separate arrival clip. Voluntary and forced launches use controller height. The unit origin is on the sole plane, with the capsule center 90 cm above that point.
5. Interpolate the four surrounding aim samples for yaw in −60° to +60° and pitch in −35° to +35°. In engine space yaw is positive to the right, pitch positive up. Aim affects the spine and its descendants. Directional casts and fire add local rotation and translation differences from their own frame zero. Directional hit reactions add the same type of differences after the shot layer. The legs retain the underlying gait.
6. Blend from the last evaluated pose, including any interrupted action. Normal fades last about 0.1 to 0.15 seconds. The beacon resets directly to its hip attachment after placement so it never interpolates across the body. The removable cell and beacon positions during manipulation are keyed on the authored skeleton. The tab and tail use repeatable baked secondary motion.
7. For grounded travel and idles, use the room's analytic height profile to adapt both feet. A two-segment leg solve preserves segment lengths, follows the authored knee plane and inclines the ankle to the ramp. Stance anchors correct horizontal drift. The lower contact determines pelvis drop. Apply the result and update the camera, marker readout and visual cues.

## Priority and termination

| Priority, highest first | Live behavior |
|---|---|
| Death, held death, respawn | Death clears active overlays and can replace a cast, jump or disable. Additional death requests have no effect. Transfer into the corresponding held pose with zero fade. L or Enter begins respawn from held death and clears restrictions. |
| Front or back knockdown | Continue into the matching prone loop. Enter selects the corresponding supported getup. |
| Knockup or knockback | Forced launch, uncontrolled air and heavy landing, or controller-driven backward displacement |
| Sleep | Sleep start, breathing loop, Enter to wake |
| Stun | Stun start, disoriented loop, Enter to clear |
| Jump | Start, air, fall and light landing, with interruptible height |
| Committed actions | Melee, reload, beacon, ground or self cast, channel, charge, uplink, social actions, turns, dashes and blink replace locomotion. Locomotion input resumes at completion. |
| Ground travel | Idle, walk, run, sprint, start and stop permit aim, fire, directional cast and additive reactions |

Higher priorities can preempt lower states. Same-rank full-body requests do not restart an action. Backspace cancels ordinary actions with a fade and explicitly routes channel to interrupt, charge to cancel and uplink to cancel. Enter routes these to end, release and end respectively. These transitions accept input during entry or at any point in the sustained loop. The pose at interruption is retained for blending. Named finish or cancellation clips then return to travel.

Root blocks voluntary movement while preserving upper-body layers. Silence suppresses casts and sustained abilities, and disarm suppresses fire, melee and reload. Stasis holds the current sample. Fear moves away from the calibration target and charm approaches it. Taunt maintains attention on the target. Studio boundary limits apply to all travel, including dashes. Reset before measuring a full dash near a wall.
