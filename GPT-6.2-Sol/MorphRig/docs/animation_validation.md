# Blender motion validation

The delivered Operative was checked in Blender 5.1.1 at the authored rate of 30 FPS. The canonical actions and their `BAKED_` counterparts were tested on the deformation armature in `source/Operative.blend`.

| Check | Result |
| --- | --- |
| Required inventory | 96 editable actions and 96 separate baked actions. All 85 motion durations fell inside the inventory ranges. The 11 source poses each occupied one frame. |
| Distinctness | The baked curve paths and sampled values yielded 96 distinct signatures. |
| Event markers | Blender source marker counts and the inclusive ranges matched the manifest for all 96 entries. |
| Loop joins | First and last deformation-bone transforms matched within 0.00003 per matrix component on every loop. |
| Terminal continuity | The two death end frames matched their corresponding held poses to the same matrix tolerance. |
| Root travel | The four dash end roots each moved 2.000 m along their authored direction. Root translation is keyed separately from hip motion. |
| Aim calibration | The emitter muzzle axis was measured on all nine poses. Its largest absolute yaw error was 2.94° and its largest absolute pitch error was 2.55° against the nominal grid. |
| Gait contact solve | 428 declared stance samples were checked across all 17 gait cycles. The largest evaluated ankle target error was 4.13 cm at frame 2 of `sprint_f`, with a 3.91 cm worst vertical error. |
| Dialogue | The authored facial and body tracks span frames 1–412, covering the 13.700-second WAV. |

The gait pass corrected target clipping by compensating pelvis height for actual leg reach. The heel and articulated forefoot return to the ground plane during the authored roll. The ankle error above measures interpolation against the source solver target.

Rendered pose checks used the delivered LOD0 mesh and materials. The checks included forward and lateral walk, forward run, three aim samples, two floor poses and all seven deformation review actions. The planted-hand review was revised after inspection so the palm reaches the floor beside the leading foot and the opposing knee supports the pose.

To inspect those additional poses, select the Operative rig, open the Action Editor and choose `review_overhead_reach`, `review_deep_squat`, `review_crossed_reach`, `review_torso_twist`, `review_kneeling`, `review_planted_hand` or `review_closed_grip`. Each is held at frame 1. The last two show the lowered support and the power-cell grasp.

The aim numbers use the forward axis of `emitter_muzzle` in Blender. The stance and visual checks describe the authored clips on flat ground.

## FBX and Unreal import audit

The 96 binary FBXs each contain one take with 711 transform channels across the 78 deformation bones and the FBX armature node. Blender writes the scene label `TESSERA / Operative 07` as the embedded take name. The filenames identify the clips and the manifest records both the take and its distinct Blender bake action.

The audit checked 68,256 FBX curves. Every motion curve carries the individual frame samples at 30 FPS. The timestamps differed from the exact sample grid by at most one FBX tick, about 0.022 nanoseconds. The 11 static source poses expand to two identical keys per channel in FBX and a 1/30-second Unreal animation carrier. The four FBX root translation tracks retained 2.000 m of travel along their intended directions.

Unreal's import report identified all 96 assets at their manifest paths, and corresponding `.uasset` files were checked on disk. The largest reported clip-duration difference from the corresponding FBX sampling span was 0.00000019 seconds.
