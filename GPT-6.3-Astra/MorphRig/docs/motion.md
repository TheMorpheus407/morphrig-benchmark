# Motion authoring and contact review

## Editing the score

`source/generators/motion.py` contains the authored performances. The editable actions in `source/Operative.blend` use the same 30 Hz clock. Change keys in a copy of the action for a local revision, or edit the score and regenerate the library for a change that should propagate through related poses. A full rebuild overwrites the generated Blender file. Save interactive changes separately first.

The first sample of every action is frame 1. Frame 1 corresponds to time zero. An action lasting N intervals has N+1 samples and lasts N/30 seconds. A static pose has a single sample. Loop endpoints repeat the first sample. Exclude the repeated endpoint when looping by hand. The manifest contains the per-action time, markers, nominal speed and transition metadata.

To adjust a preparation, find the relevant function in the table and move its pose key or adjust its controls. The `at` function interpolates through the keys with monotone cubic tangents. Add a matching second key to hold a contact. Most take keys use normalized time between 0 and 1. The reload and deploy keys use elapsed 30 Hz intervals. Dialogue uses seconds. Update the corresponding marker in `SCORE` when changing the timing of an event. The gate and interruption logic is described in [the animation contract](animation_state_contract.md).

| Score function | Main controls |
| --- | --- |
| `idle`, `torso` | Weight transfer, spine and chest expansion, gaze and neck lag |
| `gait`, `launch`, `turn_pose` | Directional support, swing, heel and ball pivots, start and stop steps, body lead |
| `jump`, `airborne`, `dash`, `blink` | Compression, launch, flight, landing and translation policy |
| `aim`, `fire`, `melee`, `cast` | Upper-body grid, rhythmic impulses, full-body arcs and releases |
| `reload_cell`, `deploy`, `sustain` | Attached object motion, grip targets, channel, charge and Uplink phases |
| `hit`, `knocked_back`, `disable`, `down` | Impact direction, interrupted control, floor contacts, supported recovery and held poses |
| `social`, `dialogue` | Re-activation, celebration, greeting, disappointment, line readings and emphasis |

The `pose` shorthand maps to the explicit keys in `_KEYS`. Locations are metres, Z is up, forward is −Y and the character's left is +X. `h` positions the pelvis. `p`, `s`, `c`, `n` and `a` rotate the pelvis, spine, chest, neck and head in sequence, in XYZ degrees. `L` and `R` position the wrists, `l` and `r` the ankles. Prefixes `e` and `k` set the elbow and knee poles. The wrist uses `rL` or `rR`, and the ankle and toe use `al`, `ar`, `tl` and `tr`. `gL` and `gR` set the grasp from thumb through pinky. A scalar gives a coordinated curl. `wL` and `wR` fan the fingers.

The score reconstructs selected fast arm sweeps from a filtered rotation sequence near ambiguous pole directions. The first and final poses remain keyed. While editing in an existing Python process, call `motion.arm_tracks.cache_clear()` before regenerating affected sweeps. The regular Blender build starts a fresh process. The two secondary links are sampled in `catalog.frames`.

## Contact landmarks

* The walk, run and sprint use 28, 18 and 14 intervals at 150, 400 and 650 cm/s. A left strike starts the loop, and the right strike follows at half a cycle. The support fractions are 0.535, 0.298 and 0.226. Each support target travels opposite the controller velocity. The second part of the cycle carries the foot through a lifted swing with matched horizontal velocities at liftoff and strike. Diagonal and lateral travel offset the tracks to give the crossing leg clearance.
* The nine aim samples use right forearm direction. In Blender, left yaw is +60°, right yaw is −60°, up pitch is +35° and down pitch is −35°. Unreal uses positive yaw to the right. During directional layering, apply the difference from the first action sample over the interpolated aim pose. Both feet keep the underlying locomotion.
* Each dash displaces the root 2 m. During turn and pivot clips the controller supplies the heading change between normalized times 0.15 and 0.85. The planted foot compensates for that rotation. Blink displacement belongs to the host event.
* The power cell moves away from its seat between elapsed intervals 18 and 44 of `reload`. The palm anchor stays locked between intervals 16 and 53. In `deploy` the left hand gathers the beacon from the hip, carries it forward and releases on interval 34. Use a side or three-quarter view and half speed to follow the object paths.
* `knockdown_front` and `knockdown_back` name the landing surface of the body. The corresponding prone and getup actions share the same contact poses. Death names indicate the incoming direction. `death_front` settles face up and `death_back` settles face down. Each held pose uses the exact terminal sample.
* Check the overhead reach in `victory`, squat and planted hand in `land_heavy`, crossed reach in `cast_self`, torso twist in `melee_1`, kneeling in `sleep_loop`, and closed grasp in `reload`. In `dialogue` the countdown changes the visible fingers from three to one before the operator presses the console and lifts their gaze.

## Repeating the source checks

Run the following command from the MorphRig directory. It opens the delivered Blender file without saving changes.

```sh
blender -b --factory-startup --python-exit-code 1 -P tools/check_motion.py
```

The check compares take counts and timing to the inventory, evaluates every sample, and reports extrema with a clip name and frame. Append `-- --quick` to skip the vertex scan. Stance drift measures the lateral position of the moving support target after subtracting the heel or ball roll and adding the nominal controller travel. The grip check compares the transformed hand anchor with each prop pivot. These measurements cover the Blender actions at source sample times. They do not measure fingertip surface clearance, between-frame interpolation or terrain adaptation in the packaged client. See [the showcase controls](showcase.md) for runtime review.

### Measured Blender results

The final check in Blender 5.1.1 evaluated 3,254 samples across all 96 actions. It passed the sample count, duration, marker frame, finite vertex, endpoint, travel and interaction checks. Values below report the largest measured deviation. Frames are one-based.

| Check | Maximum | Action and frame |
| --- | ---: | --- |
| In-place root drift | 0 mm | All in-place actions |
| Loop endpoint difference across deformation matrices | 0 | All loops |
| Death endpoint versus held pose, maximum matrix element difference | 3.4 × 10⁻³³ | dead_front 1 |
| Dash destination error | 0.00024 mm | dash_f 17 |
| Stance pivot drift in XY | 0.0063 mm | run_b 6 |
| Aim yaw or pitch error | 0.000072° | aim_up_left 1 |
| Beacon grip anchor deviation | 0.00031 mm | deploy 28 |
| Cell grip anchor deviation | 0.00038 mm | reload 43 |
| LOD0 vertex depth below the floor | 1.324 mm | prone_front 17 |

During review the free strap tip crossed the floor when trapped under the back. The baked secondary tracks now settle on contact for the back-lying loop and reduce swing during the corresponding fall. A small amount of surface compression remains in the face-down floor pose.
