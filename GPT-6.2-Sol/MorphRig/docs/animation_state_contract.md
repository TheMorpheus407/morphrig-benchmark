# Unreal motion controller

`AMorphOperative` owns gameplay state, movement and the clip clocks. `FMorphPoseProxy` samples imported sequences on the character's actual UE skeleton. The browser plays each entry in isolation and intentionally holds one-shot endings. Escape leaves preview. F10 restores the ground starting point, living idle, original prop state and neutral face controls.

## Layering and contacts

| Layer | Runtime behavior |
| --- | --- |
| Travel | Walk and run select from eight directions relative to character heading. Nearby sectors blend at a common phase. Playback scales to actual movement velocity. Sprint uses its forward sequence. |
| Body | Jump, land, dash, blink, melee, reload, charge, channel, Uplink, deploy and disables each own one body clock. A transition starts from the last evaluated pose and blends to the next clip over 0.14 s. |
| Aim | Four corners of the current yaw and pitch cell form a bilinear, temporally smoothed sample. The spine and arm mask leaves legs and pelvis free. Positive aim yaw is character-left. |
| Upper action | Fire, burst and directional cast layer over eligible travel. With aim on, a per-bone action delta preserves the aimed pose during recoil. |
| Hit | Four local-space reactions add the difference from their first frame. Leg and pelvis transforms stay with the base motion. |
| Face | Dialogue bone tracks play with the body. Close-up controls sample the corresponding facial pose and affect facial bones at the chosen weight. |
| Ground | Per-foot downward traces supply filtered floor height and normal. Foot markers gate bounded horizontal locks. Two-bone IK adjusts knee and ankle and a bounded pelvis offset absorbs short down-steps. |

The movement component drives in-place travel and can step onto 20 cm stairs. Dash displacement comes from the imported root track over each sample interval. A collision sweep applies that delta to the capsule. The evaluated skeletal root is locked to the first sample for those clips. Blink changes the actor transform at its marker after checking the destination floor.

## Priorities

Death stops lower-priority actions, clears stasis and plays once before holding its paired death pose. Respawn resets motion, props, position and disables. Knockup launches through movement and a landing selects the back knockdown. Grounded front and back knockdowns hold their matching prone loops and get-up follows the current side. Sleep and stun hold until their recovery input. Root stops movement and leaves upper-body actions eligible. Silence blocks casting and channel/charge initiation or release. Disarm blocks blade and emitter actions. Stasis holds the current clocks and pauses voice. The attention test reuses existing travel and face poses for retreat, approach and target tracking.

A full-body action suppresses ordinary travel. A higher-priority disable or death can replace it. Channel, charge and Uplink sustain until the matching completion or cancel input. X can interrupt a windup or sustain. Melee, reload and deploy use the complete baked contact tracks. The cell follows its skinned contact bone through both handoffs. The beacon switches to its authored standalone mesh at the release marker and reset restores the worn prop.

## Events

The manifest is copied into staged UE content. The event clock dispatches an event once when it crosses the marker's timestamp, including every traversal of a loop boundary. Transitions blend poses and advance no old clock. Multiplying playback speed changes the crossing time and preserves marker counts. Distinct muzzle markers in a burst share the same event name. The HUD draws every authored marker on the clip timeline and displays the latest event's name and clip time.

F9 plays the fixed demonstration sequence. `-MorphSmoke` also verifies asset lookup, plays the sequence and exits. The client writes `MorphRigTrace.csv` under its `Saved/Profiling` directory.
