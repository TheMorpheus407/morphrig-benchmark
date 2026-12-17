# Motion and face

Use the MorphRig sidebar's clip picker to load a performance. The Action Editor exposes each original body action under its inventory ID. The picker pairs it with the associated facial action, sets its playback range and, for `dialogue`, enables the packed voice strip. The three geometry levels share facial names and the same deformation skeleton. The supplied speech transcript, exact word/phoneme timing and sampled shape weights are in `source/audio/`. [Visemes, acting beats and regeneration](facial_performance.md)

Edit FK rotations, hand articulation or matching IK goals on the original action. `Baked • <id>` stores the evaluated deformation result. To reproduce an individual export after saving, run `blender -b source/Operative.blend -P tools/export_and_bake.py -- --only reload` from the MorphRig directory. To change the procedural choreography itself, edit `motion_score.py` under `source/generators/`. Its positions are in metres, angles in degrees and normalized action time runs from 0 to 1. The analytic knee/elbow solve in `motion.py` turns those goals into editable FK rotation curves. The seven additional `Study •` actions are frame-1 deformation inspections. [Study contact sheet](rig_studies.jpg)

The inventory contains 30 loops, 51 one-shots, four additive reactions and 11 poses. At 30 samples per second the first source frame corresponds to 0 seconds and the last sample is the end boundary. Each static pose repeats one sample for FBX compatibility. Walk, run and sprint use 150, 400 and 650 cm/s respectively. Left/right and diagonal variants preserve the body’s facing. A planted ankle moves backward in character space as the capsule advances. Each dash moves the root 2 m along one horizontal axis. Blink displacement belongs to the controller. Aim yaw is positive toward anatomical right and pitch is positive upward. [Frames, layers, speeds, markers and asset paths](animation_manifest.json)

## Measured source motion

| Measurement | Result |
|---|---|
| Loop origin and rotation seams across all 30 loops | Largest joint-origin difference 0.0011 mm. Largest angular difference below 0.00008°. |
| Four dash root displacements | 2.000 m each |
| Nine emitter aim samples | Forearm axes measured −60°, 0°, +60° yaw and −35°, 0°, +35° pitch, to 0.001° |
| Cell center to left-hand grip marker | At most 0.268 mm across frames 25–52 of reload |
| Beacon center to left-hand grip marker | At most 0.270 mm across frames 15–39 of deploy |
| Front/back death to held pose | Largest joint-origin difference below 0.001 mm, angular difference below 0.00008° |

These measurements use the evaluated source armature, anatomical grip markers and physical prop centers. `tools/validate_motion.py` reproduces them inside Blender. The numerical contact tests sample each source frame across the transfer windows. [Full measurements](motion_validation.json)
