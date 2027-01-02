# MORPHRIG Operative — Rig Usage Guide

Authoritative Blender file: `source/Operative.blend` (Blender 5.1.1, saved with packed textures).
All geometry, rigging, skinning, shape keys and animation in the file were authored procedurally by
the scripts in `source/generators/`; no third-party character or motion assets are used.

## 1. Scene organisation

| Collection | Contents | Notes |
|---|---|---|
| `CHARACTER` | `Operative_Rig` (armature), `Operative_LOD0` (visible render mesh) | LOD0: 39,036 tris, 41 shape keys, 8 material slots |
| `LODS` | `Operative_LOD1` (20,748 tris), `Operative_LOD2` (11,223 tris) | Hidden in viewport/render; enable to inspect; same rig/weights/UVs/materials |
| `PROPS` | `PowerCell`, `Beacon` | Bone-parented to `prop_cell` / `prop_beacon` in Blender; joined by skinning into the exported `Operative.fbx` |

* **Units / scale**: metric metres, scale 1.0. Standing height **1.80 m** (top of head, excluding hair/props).
* **Axes**: Blender Z-up, character faces **-Y**, character-left is **+X** (hand/eye `.L` bones on +X).
* **Ground origin**: root at (0, 0, 0), soles at z = 0 in the rest pose.
* **Prop sockets**: `prop_cell` (left forearm power-cell socket), `prop_beacon` (left hip beacon stow).
  `emitter.L` is the wrist-emitter muzzle, `blade.L` the forearm blade base (extended tip ≈ local +Y).
* **Materials**: `M_Skin`, `M_Suit`, `M_Armor`, `M_CyberMetal`, `M_Accent_Cyan`, `M_Hair`, `M_EyeTeeth`,
  `M_Mouth` (8 slots) + `M_Accent_Amber` alternate team variant (swapped into slot 5, no mesh change).
  Textures are packed in the `.blend` and also present in `source/textures/` and `export/textures/`.

## 2. Skeleton overview (84 bones total: 67 deform + 17 control)

* **Deform chain**: `root` (stable ground root) → `pelvis` → `spine_01/02/03` → `neck` → `head` → `jaw`,
  `eye.L/R`, ponytail `hair_01/02/03`.
* **Arms**: `clavicle.L/R` → `upperarm.L/R` → `upperarm_twist.L/R`, `lowerarm.L/R` → `forearm_twist.L/R`
  → `hand.L/R` → 5 fingers × 3 phalanges each (`thumb_01..03`, `index_01..03`, `middle_01..03`,
  `ring_01..03`, `pinky_01..03`).
* **Legs**: `thigh.L/R` → `calf.L/R` → `foot.L/R` → `toe.L/R`.
* **Props**: `prop_cell`, `prop_beacon`, `emitter.L`, `blade.L` (deform bones so attachments survive export).
* **Control bones (non-deforming, excluded from FBX)**: `ik_hand.L/R`, `pole_elbow.L/R`, `ik_foot.L/R`,
  `foot_roll.L/R`, `heel_pivot.L/R`, `ball_pivot.L/R`, `pole_knee.L/R`, `lookat_target`, `hand_ctrl.L/R`.

Skinned vertices use at most **5** influences (limit 8). All 96 exported actions key only the 67 deform
bones (quaternion rotations + root/pelvis translates, 30 FPS, baked every frame), so export and playback
never depend on live constraints or drivers.

## 3. Animator controls

### 3.1 Installing the panel

1. Open `source/Operative.blend`.
2. Switch to the **Scripting** workspace, choose the embedded text block **`rig_controls.py`** in the
   text editor and press **Run Script** (Alt+P).
3. In the 3D Viewport press **N** → **MORPHRIG** tab.

The same script is stored at `source/generators/rig_controls.py` and can also be run from the command
line or imported by other Python tools (`import rig_controls`). The embedded `RIG_QUICKSTART.txt` text
block repeats the short version. The rig is saved with all controls in their neutral state (FK mode,
`global_scale = 1`, look-at off).

### 3.2 Control properties (custom properties on `Operative_Rig`)

| Property | Range | Purpose |
|---|---|---|
| `ik_arm_L`, `ik_arm_R` | 0–1 | Arm IK influence. 0 = FK (baked actions use 0), 1 = IK chain on `lowerarm.*`. |
| `ik_leg_L`, `ik_leg_R` | 0–1 | Leg IK influence. 0 = FK, 1 = IK chain on `calf.*`; foot rotation copies `foot_roll.*`. |
| `global_scale` | 0.1–10 | Drives `root` bone scale (uniform global character scale, obvious in viewport). |
| `eye_lookat` | 0–1 | Drives both `eye.L/R` Damped Track constraints so the eyes follow the `lookat_target` bone. |
| `lookat_weight` | 0–1 | Head-aim weight used by the **Aim At lookat_target Bone** operator. |
| `twist_correction` | 0–1 | How much arm quaternion twist is shared into `upperarm_twist` / `forearm_twist` (volume preservation). |
| `secondary_strength` | 0–2 | Multiplier for the deterministic ponytail spring simulation. |
| `finger_curl_L/R`, `finger_spread_L/R` | 0–1 | Slider inputs for the **Apply Fingers** operator. |

### 3.3 Operators / panel buttons

* **Reset Rest Pose / Clear Action** — clears every pose-bone transform, restores all control defaults
  (FK, scale 1, IK 0, look-at 0) and unassigns the active action. Actions are *not* deleted — they remain
  in the Action Editor with a fake user. This is the required pose-reset command (button + operator
  `bpy.ops.morphrig.action(action='RESET')`, helper `rig_controls.reset_pose(rig)`).
* **Arm L/R FK>IK / IK>FK** and **Leg L/R FK>IK / IK>FK** — switch solve modes with exact **pose matching**.
  FK→IK places `ik_hand`/`ik_foot` and `foot_roll` on the current FK pose and puts the pole target on
  the outer side of the current bend plane; IK→FK evaluates the IK chain and writes the resulting
  world matrices back as exact FK `matrix_basis` values. Verified numerically: hand/foot/head position
  delta before/after switching is 0.000 m (arms and legs).
* **Foot roll (`L/R Heel Lift +15`, `L/R Toes Up -15`, or `foot_roll(rig, side, angle)`)** — requires
  IK legs (auto-matches if off). Positive angle lifts the heel and rotates `foot_roll` around the
  `ball_pivot` bone while translating `ik_foot` to keep the ball of the foot planted; negative angle
  pivots around `heel_pivot`. `heel_pivot`/`ball_pivot`/`foot_roll` bones are visible and poseable
  directly for manual contact tuning.
* **Fingers** — curl/spread sliders plus **Apply L / R / Both** (`apply_fingers(rig, side, curl, spread,
  individual=...)`). Curl bends all three phalanges per finger (up to ≈70° per joint), spread fans around
  the palm normal, and `individual={'index': extra_rad}` offsets a single finger. Individual finger
  bones can also be rotated directly in Pose Mode. `absolute=False` layers the curl onto an existing
  gesture pose.
* **Twist correction** — `apply_twist_correction(rig, amount)` distributes upper-arm/forearm twist into
  the twist helper bones (0.45 / 0.35 share by default) to preserve shoulder and forearm volume.
* **Look-at** — `set_look_at(rig, target, eye_weight, head_weight)` moves `lookat_target` (or pose it
  directly) and enables the eye constraints; `head_weight > 0` also rotates `neck`/`head` toward the
  target on top of the current pose. `lookat_target` lives at (0, -1.5, 1.55) by default in front of
  the character; move it in Pose Mode to aim the eyes.
* **Bake Hair Secondary** — `bake_secondary(rig, strength, create_copy=True)` deterministically
  simulates a damped spring (three hair chain segments, 1/30 s step) driven by head angular/linear
  motion from the active action, clamps offsets, and writes the keys into a copy
  `<action>_secondary` (fake user). Because it is a fixed-step deterministic integration it settles
  and cannot run away. The delivered actions already include authored secondary sway on `hair_01..03`;
  this operator adds or replaces it when an animator edits a clip.
* **Bake Constrained Pose to FK Action** — `bake_visual_action(rig, source_action, new_name)` samples
  the evaluated pose of all deform bones (with IK, twist, fingers, look-at active) on every frame and
  writes a clean FK action `<source>_baked` (loc/rot/scale keys) that can be exported without live
  constraints.
* **Global scale** — edit `global_scale` on the rig (panel slider). `root` scale is driven; the whole
  character and attached props scale around the ground origin. Reset restores 1.0.
* **Root / pelvis separation** — `root` is the ground-level motion/travel bone; `pelvis` is a separate
  child carrying hip translation and rotation, so pelvis bob/sway never moves the root and root motion
  clips (`dash_*`) translate the whole character 2 m.

## 4. Actions in the file

* **96 delivered body actions** (IDs match `required_animations.csv` and `docs/animation_manifest.json`):
  30 loops, 51 one-shots, 4 additive hit reactions, 11 static poses (`aim_*`, `dead_*`). 30 FPS.
* **96 `FACE_<id>` shape-key actions** driving the 40 facial shape keys (41 channels incl. Basis) for
  every body action: expression layer, gaze shifts, blinks, speech visemes for `dialogue`.
  `docs/face_animation_curves.json` contains the same curves in portable form for Unreal.
* **24 `PRESET_<name>` actions**: 7 expression presets (`neutral`, `joy_confidence`, `anger`,
  `concern_sadness`, `surprise`, `pain`, `focus`) and the 17 viseme controls (including `viseme_SIL`).
  Preset values are also listed in `docs/facial_presets.json`.

To play an action: select `Operative_Rig` → Dope Sheet/Action Editor → pick the action. Face actions
live on the shape-key animation data of `Operative_LOD0` (Shape Key Editor); `actions` with `FACE_`
prefix are not auto-assigned — assign `FACE_<id>` together with the matching body action.

## 5. Editing a pose and rebaking/exporting

1. Select an action (e.g. `melee_1`) and pick a frame, or press **Reset Rest Pose** to start from rest.
2. Pose with Pose Mode bones, IK/FK switches, foot roll, finger operators, look-at, twist correction
   and `global_scale`. Insert keyframes on the deform bones (or on control bones for arm IK / leg IK /
   look-at: `ik_hand.*`, `ik_foot.*`, `foot_roll.*`, `pole_*`, `lookat_target`; the custom-property
   values themselves are not animatable channels unless you key the rig custom properties).
3. For a rig-edited pose with IK/finger operators active, click **Bake Constrained Pose to FK Action**
   to obtain a clean FK action (`<action>_baked`), or key the deform bones directly.
4. Re-export from the repository root:
   ```bash
   blender -b --factory-startup -P tools/export_and_bake.py -- .
   blender -b --factory-startup -P tools/export_face_curves.py -- .
   python3 tools/gen_ue_data_header.py
   ```
   `export_and_bake.py` always resets the control properties to neutral (FK, scale 1) before baking,
   so leftover interactive settings cannot corrupt the exported clips. It rewrites `export/Operative.fbx`,
   `Operative_LOD1.fbx`, `Operative_LOD2.fbx`, `PowerCell.fbx`, `Beacon.fbx`, all 96
   `export/animations/<id>.fbx`, textures, `docs/animation_manifest.json`,
   `docs/material_and_lod_report.json` and `docs/skeleton_and_sockets.json`.
5. Re-import into Unreal with `tools/ue_import_assets.py` (see `docs/build_and_import_instructions.md`).

## 6. Facial rig

Facial articulation is a hybrid of shape keys (40 non-basis keys on LOD0/LOD1/LOD2) and the `jaw`,
`eye.L`, `eye.R` bones:

* **Eyes**: `eye.L/R` bones drive eyeball rotation; `blink_L/R`, `squint_L/R` shape keys drive lids;
  `eye_lookat` constraint tracks `lookat_target`.
* **Brows/cheeks**: `brow_raise_L/R`, `brow_lower_L/R`, `cheek_raise_L/R`.
* **Mouth**: `mouth_smile_L/R`, `mouth_frown_L/R`, `mouth_wide`, `mouth_pucker`, `mouth_funnel`,
  `mouth_close`, `lip_upper_raise`, `lip_lower_raise`, `jaw_open`.
* **Tongue/teeth**: `tongue_raise`, `tongue_out` (teeth and tongue are modeled geometry in `M_EyeTeeth`
  / `M_Mouth`).
* **Visemes** (17): `viseme_SIL`, `AA`, `AE`, `EE`, `IH`, `OH`, `OO`, `UH`, `PP`, `MM`, `FF`, `TH`,
  `SS`, `CH`, `RR`, `LL`, `NN`. The mapping and phoneme construction are documented in
  `docs/facial_presets.json` and `source/generators/gen_dialogue.py`; `viseme_SIL` is all-zero and is
  implicit silence in Unreal (39 remaining morph targets: 23 expression/jaw/tongue + 16 visemes).
* LOD0 keeps all shape keys; LOD1/LOD2 carry decimated copies of the same shape keys so facial
  animation survives LOD switching.

The delivered dialogue speech performance (`dialogue`, 458 frames = 15.233 s at 30 FPS, audio
15.245 s) is driven by `FACE_dialogue` (visemes, blinks, brow/cheek expression, gaze) and the body
action (weight shift, gesture, one clear emotional shift). Audio and transcript are in `source/audio/`.

## 7. Known rig / source limitations

See `docs/known_issues.md` for the honest list (e.g. LOD1/LOD2 carry simplified corrective behavior,
Blender-only Corrective Smooth modifier is not exported to Unreal, finger curl is an operator rather
than a live slider driver).
