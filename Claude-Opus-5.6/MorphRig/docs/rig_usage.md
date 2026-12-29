# Rig usage

File: `source/Operative.blend` (Blender 5.1). Everything is already built; no add-on and no script run is needed to animate.
The animator panel lives in the 3D view sidebar (`N`) under **Operative**. It comes from the embedded text `rig_ui.py`.
If Blender blocks scripts on load, open the Text Editor, select `rig_ui.py` and press *Run*. The rig also works without the panel, because every option is a normal custom property.

## The two skeletons

| Object | Purpose |
|---|---|
| `Operative_Rig` | Control rig. Animate the `c_*` bones only. `m_*` (mechanism) and `o_*` (result) bones are hidden. |
| `Operative_Skeleton` | 93 deformation/export bones, one root. Follows the control rig by constraints and is what gets baked. |

Scene units are metres. The character is 1.80 m tall, faces −Y, stands with the soles on Z = 0. Unreal receives centimetres at import scale 1.

## Controls

| Control | Use |
|---|---|
| `c_global` | Places and **scales the whole character** (scaling is uniform and only meant here). |
| `c_root` | The game root. Only the dash clips move it. |
| `c_cog`, `c_pelvis` | Body mass and hip-only motion. The root never follows the pelvis. |
| `c_torso`, `c_spine_*`, `c_neck`, `c_head` | Whole torso, single spine joints, neck and head. `head_follow` on `c_settings` keeps the head level (0) or lets it follow the chest (1). |
| `c_look`, `look_head`, `eye_track` | Look-at target and how much head and eyes follow it. `c_eyes` turns both eyes, `c_eye_l/r` one eye. The lids follow the gaze. |
| `c_clavicle_*` | Shoulder girdle, use it together with raised arms. |
| `c_hand_ik_*`, `c_elbow_pole_*` | IK arm. `hand_space_*` sets the parent of the hand target: 0 root, 1 chest, 2 body mass, 3 head, 4 right emitter, 5 right hand. |
| `c_upperarm_fk_*`, `c_lowerarm_fk_*`, `c_hand_fk_*` | FK arm. |
| `c_foot_ik_*`, `c_knee_pole_*`, `c_toe_*` | IK leg. Foot properties: `roll` (negative = heel, positive = ball, then toe), `toe_tip`, `heel_twist`, `ball_twist`, `bank`, `ankle_pitch`. |
| `c_thigh_fk_*` … | FK leg. |
| `c_fingers_*` | Curl per finger, `spread`, `thumb_opp`. Every phalanx also has its own control for prop contact. |
| `c_emitter_r`, `c_cell`, `c_beacon`, `blade` | Recoil slide, power cell, beacon and blade extension. `cell_space` (0 emitter, 1 left hand, 2 root) and `beacon_space` (0 belt dock, 1 left hand, 2 ground) hand the prop over. |
| `c_hair_*`, `c_strap_*` | Secondary motion. The clips contain the simulated result as ordinary keys. |
| `c_face` | 43 face channels plus `jaw`, `tongue_up`, `tongue_out`, `tongue_back`. |

`arm_ik_*` and `leg_ik_*` on `c_settings` blend FK (0) and IK (1).

**Switching without a jump:** use *to FK* / *to IK* in the panel. The measured mismatch after switching is at most 0.01 cm.

**Reset:** *Reset pose* returns every control and slider to the rest pose, *Reset selected* only the selected bones.

## Actions

* `<name>`: editable control curves, for example `melee_1`.
* `BAKED_<name>`: the export action with two slots, skeleton and face morphs.
* `test_*`: overhead reach, deep squat, crossed arms, torso twist, kneel, planted hand, closed grip.
* `face_*`, `viseme_*`: the expression presets and viseme shapes.

Load an action with *Operative Clips* in the panel. It resets the rig first, so no channel is left over from the previous clip.

## Change a pose and export it again

1. Load the action, edit the controls or curves, save the file.
2. Press *Rebake active action*, or let the export script do it:

```
blender -b source/Operative.blend --python-exit-code 1 -P tools/export_and_bake.py -- --rebake --only melee_1
```

3. Re-import: `tools/build_linux.sh --import` or only `tools/import_unreal.py anim data`.

`--rebake` evaluates the constraints of the rig again. The animation events stay in the text block `clip_metadata.json`.

## Volume and corrective bones

`shoulder_corr`, `elbow_corr`, `hip_corr`, `knee_corr` and `pauldron_r` turn by half of their joint and carry the skin around it, so elbows, knees and shoulders keep their volume.
`*_twist_*` bones spread the roll of the upper arm, forearm, thigh and shin. Unreal recomputes all of them after its own IK with the same formulas.
The corrective morph `blink_mid` keeps the lid on the eyeball halfway through a blink.

## Face

`c_face` drives 43 morph channels, the jaw bone and three tongue bones. Channels ending in `_l` and `_r` are independent. `jaw` = 1 opens 26 degrees.
Gaze is on `c_eyes` and `c_eye_l/r`. Blender drivers and the Unreal face controller read the same values, stored in `docs/face_map.json`.

**Expression presets:** neutral, joy, anger, concern, surprise, pain, focus. In Blender they are the actions `face_*`.

**Visemes** (project names, not a vendor standard; actions `viseme_*`):

| Viseme | Sounds (IPA) | Shape |
|---|---|---|
| `sil` | pause | neutral |
| `MBP` | p b m | lips pressed and sealed |
| `FV` | f v | lower lip tucked under the upper teeth |
| `AA` | ɑ a | jaw wide open |
| `AE` | æ | open and wide |
| `EH` | ɛ e | half open, slightly wide |
| `EE` | i j | wide, almost closed |
| `IH` | ɪ | relaxed wide |
| `UH` | ʌ ə ɐ | relaxed open |
| `OH` | ɔ o ɒ | open and rounded |
| `OO` | u ʊ | narrow and rounded |
| `W` | w | tight pucker |
| `R` | ɹ ɜ | slight rounding, tongue raised |
| `L` | l | tongue tip up, mouth open |
| `TH` | θ ð | tongue between the teeth |
| `TDN` | t d n | tongue tip behind the teeth |
| `SZ` | s z | teeth close, lips wide |
| `CHSH` | ʃ ʒ, second half of tʃ dʒ | lips funnelled |
| `KG` | k ɡ ŋ | back of the tongue raised |

Diphthongs use two visemes, for example eɪ = `EH` then `EE`, aɪ = `AA` then `IH`, oʊ = `OH` then `OO`. h keeps the neighbouring shape.

In `dialogue` the shapes come from the phoneme times in `source/audio/dialogue_alignment.json`. Neighbouring sounds overlap with different strength: closures such as `MBP` and `FV` win, vowels give way. At p, b and m the lips always meet: the jaw closes further and `lip_seal` takes up the rest.
The result is baked into ordinary keys on `c_face`, one per frame, together with gaze, blinks and the change from confidence to concern to resolve.

## Team variants

*Team A* and *Team B* in the panel swap the material set. Mesh and rig stay the same. The materials are `M_Operative_*` (cyan, triangle icon) and `M_Operative_*_TeamB` (orange, square icon).

## Regenerating from scratch

Mesh, textures, rig and clips were authored procedurally with the Python files in `source/generators/`. They are included for reference and full reproduction, see `build_and_import_instructions.md`.
Running them replaces the .blend, so keep manual edits in a copy.
