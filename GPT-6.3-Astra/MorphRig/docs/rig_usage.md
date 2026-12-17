# Operative · animator guide

## Opening and switching takes

Open `source/Operative.blend` in Blender 5.1.1. The file opens on the first frame of `idle_relaxed`. The two reduced meshes are hidden. Keep just one level visible during review. Solid display uses the painted vertex colors. Use Material Preview or Rendered mode for the weave, normal map and luminous accents.

1. Select **Armature** in the Outliner and enter Pose Mode. Enable **Show Overlays** in the viewport header. Use the armature's **In Front** flag to see occluded bones.
2. Change a timeline area to **Dope Sheet → Action Editor**. Pick a take from the action selector. All 96 names follow the CSV. The 42 extra `Face_` actions show the individual controls on the neutral body. Each action has its own channel groups. Name and save a copy before making variants.
3. For the optional helper panel, change an area to **Text Editor**, select the included `pose_tools.py` and click **Run Script**. Return to the viewport, press N and choose **Motion**. This registration lasts for the session. Opening the asset and playing its actions need no Python execution.
4. **Fit range to action** sets the scene to the take length. Motion starts at frame 1. Subtract one frame at the end of cyclic playback to avoid showing the duplicated end sample twice. Switch the Sequencer sound strip **Dialogue** from muted to audible for the `dialogue` take. Mute it for other takes.
5. **Reset to bind pose** unlinks the current take, zeroes pose deltas and releases all planting and gaze constraints. The retained library actions stay in the selector. The same command in the Blender console is `bpy.ops.mr.apply(mode='reset')` after the panel is registered.

## Controls

The rig uses metres, +Z up and −Y forward. The left side is +X. The armature's object scale is one. Uniformly scale the armature object to scale the whole unit, including its mesh children. Keep scale one when publishing. Move the floor ring `root` for trajectory. Move `pelvis` for body mass and weight transfer. Spine, chest, both clavicles, neck and head remain independent.

| Bone collection | How to use it |
| --- | --- |
| 01 · Body FK | Rotate the limb segments and torso in parent space. All supplied body takes use FK keys after the analytic limb solve. |
| 02 · IK and look | The Motion panel provides a matched FK or IK switch per limb. IK places the effector at the current end bone and puts the pole in the current bend plane. Move the hand or foot diamond, rotate it to align the wrist or ankle, and move the knee or elbow diamond to steer the bend. |
| 03 · Hands | Rotate the grip ring on local X from 0 to about 57° for curl. Local Y fans the fingers. Local means the bone's XYZ Euler channels or Local transform orientation. Adjust individual joints from the thumb through the pinky to refine contact. Grip contributes on top of the action, so start near zero on already closed poses. |
| 04 · Expression | Enable this collection for the face. Use the named eye, lip, cheek, jaw and tongue bones. Toggle the eye target to track the `look` diamond. Disable tracking before playing authored gaze. See [facial controls](face.md) for ranges and shapes. |
| 05 · Attachments | `cell` follows the right forearm and `beacon` follows the pelvis until their local transforms carry them to the hand. `tab` and `tail` control the short twin cable. The original follow and settling are explicit keys. |

**Planted feet.** With a leg in IK, rotate `heel` about local X for a heel pivot. Its child `roll` pivots the foot about the ball. Rotate `toe` independently to hold the forefoot flat while lifting the heel. Translate the foot target to relocate the plant. Leave the IK chain beneath the root and translate the pelvis to crouch. Avoid locking out the chain completely before changing poles.

**Matching and baking.** Set an FK pose first, then press the limb's IK button. Key the IK target and pole at the start and end of the contact. Match back with FK to edit the resulting segment rotations. For a live switch on a timeline, also key both constraints named Plant on the hinge and end bone, along with the pole angle and target transforms. The buttons operate on the current pose and do not insert those switch keys. For a single IK passage, bake the active frame range to a new action before switching out. The bake evaluates all pose bones, preserves the constraints for further work and disables active plant and gaze constraints on the result. Inspect the new action before replacing the original. The panel was tested by baking a six-frame two-arm IK move with a grip adjustment.

**Volume.** The extra `delt`, `elbowFold`, `wristRoll` and `hipFold` bones carry intermediate rotations through the fold regions. The solver eases the correction toward zero as a relative twist approaches 180°. These are editable tracks in the expression collection. When substantially changing a keyed FK pose, adjust the corresponding helper tracks or resample the authored score to update them. The face and fittings use separate weights from these folds.

**Publication.** The FBX exporter reads saved action tracks. Bake any active constraints first, retain the original action ID, and save the file. The panel's team switch changes the material for shaded review. Unreal uses a dynamic material and replaces its icon on F6. See [the build guide](build_and_import_instructions.md) for single-clip exports, [motion authoring](motion.md) for the source score and [the skeleton manifest](skeleton_and_sockets.json) for the complete hierarchy and sockets.
