# Operative control rig

The source opens at ground origin in a neutral A-pose. Select **Operative • Controls** in the Outliner, enter Pose Mode and enable viewport overlays with **Shift Alt Z** or the Overlays button. Enable **In Front** in Armature Object Properties when working through the suit. Bone collections separate body FK, face and fingers, IK goals, props and twist helpers.

## Load and edit an action

The embedded text **Operative rig tools.py** provides the **MorphRig** tab in the 3D View sidebar. With trusted scripts enabled, it registers when the file opens. To enable it for one session, open that text in the Text Editor and choose **Run Script**. Animation playback, native shape keys and all constraints work with the panel closed.

1. In the sidebar, select an inventory ID in **Action**, then click **Load body and face**. The panel sets the frame range and pairs the body and facial actions. For **dialogue**, it also unmutes the packed sound strip.
2. Press **Space** to play. Edit bone channels in the Action Editor or Graph Editor. A facial take uses the separate shape-key action named `FACE__` followed by the clip ID. For direct sculpt or speech edits, select the visible LOD and open Mesh Data → Shape Keys.
3. **Reset to neutral** removes the active assignments and restores FK, object attachments, gaze and expression values. Saved actions retain their keys. The same command is available to scripts as `bpy.ops.morphrig.reset_pose()` with the armature active.
4. The seven **Study •** assets in the Action Editor show overhead reach, deep squat, cross-body reach, axial twist, one knee, palm support and closed grip. **Baked •** actions store evaluated skeletal transforms for transfer. Edit the inventory action and rebake to propagate a change.

## Body and contact

| Control | Operation |
|---|---|
| `root` | Move the ground origin or turn the entire character. Scale the armature object uniformly for a scene-wide instance scale. Meshes and controls inherit object scale. |
| `pelvis`, `spine`, `chest` | Shift weight at the hips and distribute rotation along the trunk. The fully articulated clavicles provide extra shoulder reach. |
| **Arm → IK**, **Leg → IK** | Switch the selected side with its limb matched to the current pose. The operator positions the goal and pole from the current wrist or ankle and elbow or knee. Switching back copies the evaluated limb to FK. Enabling Auto Key records the switch and matched transforms. |
| `ik_arm.L/R` | Translate for reach, rotate for hand orientation. Translate the corresponding `pole_arm` to guide the elbow. In FK, rotate upper arm, forearm and hand. |
| `foot_board.L/R` | Translate or rotate the entire planted foot in IK. **Heel roll** pivots the forefoot up about the heel. **Toe roll** raises the heel about the front sole contact. The leg pole controls the knee plane. In FK, rotate thigh, shin, foot and toe separately. |
| `curl_L/R`, `spread_L/R` | Add hand-wide closure and fan to the keyed fingers. Each of the 15 phalanges per hand retains a local FK rotation. Fit the thumb and fingertips separately for a close grip. |
| `gaze`, `gaze_L/R`, `eye.L/R` | Move the gaze target with either eye's tracking weight enabled. At zero tracking weight, rotate each eye independently. Neck and head remain separate FK controls. |
| `cable.01`, `cable.02` | Two keyed cable segments follow the chest. Edit their local rotations to change lag and settling. The FBX contains their evaluated transforms. |
| `blade`, `cell`, `beacon` | Select the prop bone for local edits. The cell is parented to the cybernetic forearm and the beacon to the pelvis. Authored translation and rotation preserve hand contact through extraction and placement. |

The rig uses volume-preserving Blender armature deformation and a helper that shares wrist twist. Joint rings distribute flexion across the flexible suit and organic arm. Hard panels use local rigid weighting. Native Unreal uses the exported weights and animation. The shape of the suit can differ slightly at extreme bends across skinning implementations.

## Face, LOD and team

The **Expressions** panel applies neutral or one of six editable mouth, brow, cheek and lid combinations. Use Mesh Data → Shape Keys to tune individual values. The facial performance guide maps the visemes to the recorded words. [Facial performance](facial_performance.md)

The three **Geometry / LOD** collections use the same armature. To view another detail level, enable that collection, unhide its mesh and hide the previous one. For the alternate accent in Blender, switch the **M_Signal** material slot to **M_Signal_Aquamarine**. Both datablocks are saved. The Unreal Setup tab changes the team and its identifying mark together.

## Rebake

Save edits to the source blend, then run the following from the MorphRig folder. This command replaces the named evaluated action and writes its FBX at 30 Hz. Omit the final arguments to update all meshes and clips.

```sh
blender -b source/Operative.blend --python-exit-code 1 -P tools/export_and_bake.py -- --only reload
```

The sampler evaluates constraint results relative to each bone's rest transform. The exporter makes a clean 62-bone skeleton in centimetres, scales local translations and morph deltas, and writes one named take per file. The production .blend retains metre units and editable controls. Running **create_source.py** regenerates the procedural source, including the neutral mesh. Use **export_and_bake.py** directly to preserve hand edits.
