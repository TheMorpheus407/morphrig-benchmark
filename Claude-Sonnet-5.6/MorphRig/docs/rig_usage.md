# Operative "Relay": rig usage guide

File: `source/Operative.blend` (Blender 5.1.1). Textures are linked with relative paths from `source/textures/`.
The delivered file contains the finished character, the control rig, 96 editable control actions, 96 baked
export actions and the deformation test action. Nothing has to be generated before use.

## What is in the scene

| Object | Purpose |
|---|---|
| `Operative_Rig` | Animator control rig. Select it and work in Pose Mode. |
| `Operative_Deform` | Export skeleton (77 bones, one root). Follows the rig through Copy Transforms. Hidden. |
| `SK_Operative_LOD0` | Character mesh with 36 shape keys (visible). |
| `SK_Operative_LOD1`, `SK_Operative_LOD2` | Reduced meshes (hidden; unhide in the outliner). |
| `Widgets` | Control shapes. |

## The MorphRig panel

3D View > Sidebar (`N`) > **MorphRig**. It comes from the embedded text `morphrig_ui.py`. If Blender asks about
auto-running scripts, either allow it or open the text in a Text Editor and press *Run Script*. The rig itself
needs no scripts: it only uses simple drivers, which Blender evaluates with auto-run disabled.

* **Reset Pose**: clears every control and custom property back to the rest pose (IK on, all sliders zero).
* **Clips**: loads any of the control actions and sets the frame range.
* Per limb: the IK/FK switch and two matching buttons (*FK <- IK*, *IK <- FK*).
* Hands: `curl`, `spread`, `thumb_out`. Legs: foot `roll`. Props: blade `deploy`.
* **Face** sub panel: expressions, visemes, eyes and every individual shape.

## Controls by bone collection

| Collection | Controls | Notes |
|---|---|---|
| Root | `CTRL_root` | Moves and **uniformly scales the whole character**. Scaling any other control is not supported. |
| Torso | `CTRL_pelvis`, `CTRL_hips`, `CTRL_spine_01..03`, `CTRL_neck`, `CTRL_head` | The pelvis is separate from the root. `CTRL_head["look_at"]` 0..1 turns the head to `CTRL_look`. |
| Face | `CTRL_face`, `CTRL_eye_l/r`, `CTRL_look`, `CTRL_jaw`, `CTRL_tongue` | `CTRL_face` carries 63 properties (see below). |
| Arm_L / Arm_R | `CTRL_clavicle`, `CTRL_hand_ik`, `CTRL_elbow_pole`, `CTRL_hand` | `CTRL_hand` is the settings control: `ik_fk`, `curl`, `curl_thumb/index/middle/ring/pinky`, `spread`, `thumb_out`. |
| FK_L / FK_R | `CTRL_upperarm_fk`, `CTRL_lowerarm_fk`, `CTRL_hand_fk`, `CTRL_thigh_fk`, `CTRL_calf_fk`, `CTRL_foot_fk`, `CTRL_toe_fk` | Active when `ik_fk` = 0. |
| Fingers_L / R | `CTRL_thumb_01..03` ... `CTRL_pinky_01..03` | Individual rotations on top of the curl/spread sliders. |
| Leg_L / Leg_R | `CTRL_foot_ik`, `CTRL_knee_pole` | On `CTRL_foot_ik`: `ik_fk`, `roll`, `heel_twist`, `toe_twist`, `toe_bend`. |
| Correctives | `CTRL_corr_shoulder/elbow/wrist/hip/knee` (hidden collection) | Offsets on top of the automatic half-angle and twist behaviour. |
| Secondary | `CTRL_pony_01..03` | Ponytail. |
| Props | `CTRL_blade`, `CTRL_cell`, `CTRL_cell_world`, `CTRL_beacon`, `CTRL_beacon_world`, `CTRL_grip_l` | Blade and hand-overs, see below. |

## Common tasks

**IK / FK.** `ik_fk` = 1 is IK (default), 0 is FK. Use the matching buttons before switching so that the pose does
not jump: *FK <- IK* copies the IK result to the FK controls and switches to FK, *IK <- FK* places the IK target
and pole so that IK reproduces the FK pose and switches to IK. Positions match to within 0.05 mm. An FK arm pose
with extra upper-arm roll cannot be reproduced exactly by pole-vector IK (about 12 degrees of roll in a walk);
joint positions still match.

**Planted contact, foot roll and pivots.** Keep `CTRL_foot_ik` still (it is parented to the root) and animate the
pelvis: the foot stays planted. `roll` < 0 rocks on the heel, 0..40 lifts the heel about the ball, above 40 rolls
onto the toe tip. `heel_twist` and `toe_twist` pivot about heel and toe, `toe_bend` bends the toe joint.

**Grips and props.**
* Fingers: `curl` = 1 closes the hand (closed grip); add per-finger values or rotate single phalanges for contact.
* Blade: `CTRL_blade["deploy"]` 0 (folded along the forearm) to 1 (extended).
* Power cell and beacon: `hold` = 1 attaches the prop to the left hand (`CTRL_grip_l` adjusts the grip), `place` = 1
  leaves it at `CTRL_cell_world` / `CTRL_beacon_world`. Animate both values to hand the prop over, and switch
  them from 0 to 1 within one frame: an in-between value draws the prop part of the way back to where it is carried.

**Look and eyes.** `CTRL_look` is the look-at target. `CTRL_face["look_target"]` 0..1 makes the eyes track it,
`CTRL_head["look_at"]` the head. Independent eye angles: `eye_yaw_L/R` (+ = character's left), `eye_pitch_L/R`
(+ = down). The eyelids follow the eyeballs however they are turned: by these sliders, by `CTRL_eye_l/r` or by
the look-at target.

**Face.** `CTRL_face` has the 36 morph shapes (L and R separately), `jawOpen`, 14 visemes (`vis_*`), 7 expression
presets (`exp_*`) and the eye angles. Presets and visemes add to the direct shape values through drivers.
**Viseme to phoneme mapping** (no proprietary standard is assumed). `source/audio/dialogue_alignment.json`
lists every phoneme of the speech sample with its start and end time (IPA symbols from the speech synthesiser).
`PHONEME_VISEME` in `source/generators/mg_morphs.py` maps each phoneme to one of these visemes:

| Viseme | Mouth shape | Phonemes |
|---|---|---|
| `vis_sil` | rest | pauses |
| `vis_PP` | lips pressed together (closure) | p b m |
| `vis_FF` | lower lip to upper teeth (labiodental) | f v |
| `vis_TH` | tongue between the teeth | θ ð |
| `vis_DD` | tongue to the ridge (tongue-teeth) | t d n l ɾ ɫ ʔ |
| `vis_kk` | back of the tongue | k ɡ ŋ x h |
| `vis_CH` | funnelled consonant | ʃ ʒ tʃ dʒ |
| `vis_SS` | teeth close, spread | s z |
| `vis_RR` | slightly rounded | ɹ r ɻ ɚ ɜ ɝ |
| `vis_AA` | open vowel | a ɑ æ ʌ ɐ |
| `vis_E` | mid wide vowel | e ɛ ə ᵊ |
| `vis_IH` | wide vowel | i ɪ j ᵻ |
| `vis_OH` | rounded open vowel | o ɔ ɒ |
| `vis_OU` | tightly rounded vowel | u ʊ w ʉ |

**Secondary motion.** The ponytail controls can be keyed by hand. The delivered clips contain a reproducible
spring simulation of the ponytail (`source/generators/anim_secondary.py`) baked into those controls.

**Global scale.** Scale `CTRL_root` uniformly. The export uses scale 1.

## Editing a clip and rebaking

1. `MorphRig` panel > **Clips** > pick the clip (control action with the clip's name, e.g. `melee_1`).
2. Edit the keys (Dope Sheet / Graph Editor). Poses, props and face are all keys on `Operative_Rig`.
3. Save, then from the repository root:

   ```sh
   blender -b source/Operative.blend -P tools/export_and_bake.py -- --rebake melee_1
   ```

   This samples the rig into `BAKE_melee_1`, **saves the .blend**, and rewrites the FBX files, curve files and
   manifests. Without clip names every clip is rebaked. The length follows the action's frame range.
4. Bring it into Unreal with `tools/build_linux.sh --import` (see `build_and_import_instructions.md`).

`dead_front` and `dead_back` were generated as copies of the last frame of their death clips, so that the two join
exactly. After changing the end of a death clip by hand, copy the pose at its last frame into the matching
`dead_*` action and rebake both.

Notes: the `BAKE_*` actions are export output, do not edit them. Event markers, travel speeds and foot contact
spans are stored in the clip table (text `morphrig_clips.json` in the .blend) written by the generator; if a
timing change moves a contact frame, adjust the table there as well. The full generator
(`source/generators/build_operative.py`) rebuilds the file from scratch and therefore discards hand edits.

## Deformation test poses

Action `rig_deformation_test` (load it from the Clips menu; one timeline marker per pose): rest, overhead reach,
deep squat, crossed-arm reach, torso twist, kneeling, planted hand support, closed grip. A rendered sheet with
three views of each pose is `docs/rig_deformation_tests.png`:

```sh
blender -b source/Operative.blend -P tools/render_rig_tests.py
```

## Checking clips after editing

```sh
blender -b source/Operative.blend -P tools/validate_animations.py -- [clip ...]
blender -b source/Operative.blend -P tools/check_penetration.py -- [clip ...]
blender -b source/Operative.blend -P tools/check_inventory.py -- ../required_animations.csv
```

The first reports foot slip in planted frames, floor penetration, largest per-frame rotation step, wrist twist,
loop closure and the seams between connected clips; the second reports forearms or hands that go into the head
or torso; the third compares the clip table with the required list.

The generator keeps arms out of the body in two ways: the elbow search avoids swivel angles that put the forearm
into the trunk, and a clearance pass (`anim_clearance.py`) moves hand targets outward in the clips that still
needed it.
