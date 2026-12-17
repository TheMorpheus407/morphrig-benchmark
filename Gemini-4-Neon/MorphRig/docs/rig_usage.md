# MorphRig Operative — Rig & Facial Usage Guide

## 1. Asset Overview
- **Source file:** `source/Operative.blend` (Blender 5.1.1, Metric meters, `1.0 BU = 1.0 m`, standing height `1.80 m`)
- **Orientation:** Front `-Y`, Up `+Z`, Character Left `+X`
- **Armature:** `Armature` (75 connected `DEF` deformation bones under single stable `root`, plus 104 animator control & mechanism bones = 179 total bones)
- **Meshes:** `Operative_LOD0` (27,798 tris), `Operative_LOD1` (16,634 tris), `Operative_LOD2` (9,416 tris), plus `SM_Operative_Beacon` standalone prop mesh.

## 2. Bone Collections
Open the Armature Data Properties -> **Bone Collections** to toggle visibility:
- `CTRL_BODY`: `ctrl_root`, `ctrl_pelvis`, `ctrl_spine_01..03`, `ctrl_neck_01..02`, `ctrl_head`, `ctrl_clavicle_l/r`
- `CTRL_IK`: `ctrl_hand_ik_l/r`, `ctrl_elbow_pole_l/r`, `ctrl_foot_ik_l/r`, `ctrl_foot_roll_l/r`, `ctrl_knee_pole_l/r`
- `CTRL_FK`: `ctrl_upperarm_fk_l/r`, `ctrl_lowerarm_fk_l/r`, `ctrl_hand_fk_l/r`, `ctrl_thigh_fk_l/r`, `ctrl_calf_fk_l/r`, `ctrl_foot_fk_l/r`, `ctrl_ball_fk_l/r`
- `CTRL_HANDS`: Individual controls for all 5 fingers × 3 phalanges on both hands (`ctrl_{thumb,index,middle,ring,pinky}_{01,02,03}_{l,r}`)
- `CTRL_FACE`: `ctrl_look_at`, `ctrl_eye_l`, `ctrl_eye_r`, `ctrl_jaw`, `ctrl_tongue_01..02`
- `CTRL_PROPS`: `ctrl_blade_r`, `ctrl_power_cell`, `ctrl_beacon`
- `CTRL_SEC`: `ctrl_sec_cable_01..04` (dorsal neural data-cable), `ctrl_sec_hair_01..03` (side-swept hair fringe)
- `DEF` *(hidden by default)*: Exported 75-bone deformation skeleton
- `MCH` *(hidden by default)*: Internal IK, reverse-foot, and prop-docking mechanism bones

## 3. Embedded Rig UI Panel (`N-Panel -> MorphRig`)
`Operative.blend` embeds `operative_rig_ui.py` (also provided standalone in `source/generators/operative_rig_ui.py`). Allow auto-run scripts (or run `operative_rig_ui.py` from Blender's Text Editor) to open the **MorphRig** sidebar panel:
- **Reset Rest Pose button:** Resets all control bones, custom rig properties, and facial shape keys cleanly to neutral A-pose (`0.002 mm / 0.000 deg` rest accuracy).
- **IK / FK Switching & Pose Matching:** Sliders `ik_fk_arm_l/r` and `ik_fk_leg_l/r` on `ctrl_pelvis` (`0.0 = FK`, `1.0 = IK`) with one-click **`->IK`** and **`->FK`** pose-matching snap operators so switching mid-animation causes zero pop.
- **Reverse-Foot Roll:** Rotate `ctrl_foot_roll_l/r` around local `X`:
  - `< 0 deg`: pivots backward onto heel (heel strike)
  - `0..45 deg`: lifts heel while pivoting smoothly on ball of foot
  - `> 45 deg`: rolls onto toe tip
- **Root / Pelvis Separation & Global Scaling:** Translate `ctrl_root` ONLY for root-motion clips (`dash_f/b/l/r`); scale `ctrl_root` uniformly to scale the entire character cleanly. Translate/rotate `ctrl_pelvis` independently for body motion.
- **Hand & Finger Controls:** Use `hand_curl_l/r` and `hand_spread_l/r` on `ctrl_pelvis` for rapid fists/grips, then fine-tune any individual phalanx bone in `CTRL_HANDS` additively for exact prop contact.
- **Prop Controls (on `ctrl_pelvis`):**
  - `blade_extend` (`0..1`): extends/retracts the right cybernetic forearm blade (`+26.5 cm`).
  - `cell_attach_emitter` / `cell_attach_hand_l`: seamlessly transfers the removable Power Cell between the right wrist emitter bay, the left hand grip (`reload`), and free `ctrl_power_cell` world control.
  - `beacon_attach_hip` / `beacon_attach_hand_l`: transfers the Deployable Beacon between the left hip dock, the left hand grip, and planted floor `ctrl_beacon` (`deploy`).
- **Team Variant Switcher:** One-click switch between `Team A (Vanguard Cyan / Double-Chevron)` and `Team B (Solar Amber / Split-Hex)`.

## 4. Facial Rig & Documented Viseme Mapping
The facial rig combines **deformation bones** (`eye_l`, `eye_r`, `jaw`, `tongue_01`, `tongue_02`) with **49 facial morph targets (shape keys)** plus **8 angle-driven body corrective shape keys** (`corr_shoulder_up_l/r`, `corr_elbow_bend_l/r`, `corr_hip_flex_l/r`, `corr_knee_bend_l/r`).

### Expression Presets (Neutral + 6 Required)
Available in Blender (`MorphRig` N-Panel) and Unreal Engine (`Facial Rig` HUD tab):
`neutral`, `joy_confidence`, `anger`, `concern_sadness`, `surprise`, `pain`, `focus`.

### Independent Left/Right Controls
`eye_blink_l/r`, `eye_wide_l/r`, `eye_squint_l/r`, `brow_up_inner_l/r`, `brow_up_outer_l/r`, `brow_down_l/r`, `cheek_raise_l/r`, `cheek_puff_l/r`, `nose_sneer_l/r`, `jaw_open`, `jaw_left`, `jaw_right`, `mouth_close`, `mouth_smile_l/r`, `mouth_frown_l/r`, `mouth_wide_l/r`, `mouth_pucker`, `mouth_funnel`, `mouth_upper_up_l/r`, `mouth_lower_down_l/r`, `mouth_press_l/r`, `mouth_stretch_l/r`.

### Documented Viseme Inventory & Phoneme Mapping
| Viseme Morph Target | Phoneme Class | IPA / English Examples | Articulation Behavior |
|---|---|---|---|
| `vis_sil` *(all 0)* | Silence / Rest | Pause | Closed lips with zero visible gap |
| `vis_PP` | Bilabial closure | `p, b, m` (*phase, ballast, mark*) | Sealed pressed lips |
| `vis_FF` | Labiodental | `f, v` (*off, feedback, forward*) | Lower lip tucked to upper teeth |
| `vis_TH` | Tongue-to-teeth | `θ, ð` (*three, through, this*) | Parted lips, articulated tongue tip forward |
| `vis_DD` | Alveolar | `t, d, n, l` (*drifting, center, locked*) | Raised tongue tip behind upper teeth |
| `vis_kk` | Velar / Glottal | `k, g, ŋ, h` (*spike, backup, hold*) | Mid-open jaw, tongue dorsum raised |
| `vis_CH` | Postalveolar | `ʃ, ʒ, tʃ, dʒ` (*push*) | Narrow rounded lip protrusion |
| `vis_SS` | Sibilant | `s, z` (*signal, stabilized, sector*) | Close teeth gap, widened lip corners |
| `vis_RR` | Rhotic | `r, ɹ, ɚ` (*relay, reroute, forward*) | Lightly rounded lips, retracted tongue |
| `vis_AA` | Open vowel | `ɑ, æ, ʌ, ə, aɪ` (*ballast, backup, flat*) | Full open jaw + lowered tongue |
| `vis_EE` | Wide vowel | `i, ɪ, eɪ, ɛ` (*relay, three, feedback*) | Wide retracted lip corners |
| `vis_OO` | Rounded vowel | `u, ʊ, oʊ, ɔ, w` (*hold, north, through*) | Rounded funneled lips |

## 5. Editing Poses & Re-Baking Export Actions
Every one of the 96 entries exists in `Operative.blend` as **two Slotted Actions**:
1. `CTRL_<id>` — editable control-rig curves, rig switch properties, and facial shape keys.
2. `<id>` — clean baked `DEF`-skeleton + evaluated shape-key (facial + corrective) action used for FBX export.

To edit any pose or animation and rebake cleanly without regenerating the character:
1. Open `source/Operative.blend`, bind `CTRL_<id>` on `Armature`, edit keyframes on `CTRL_*` bones or facial shape keys, and save.
2. Run the reproducible rebake & export command:
   ```bash
   blender -b --factory-startup --python-exit-code 1 -P MorphRig/tools/export_and_bake.py -- --rebake
   ```
3. Re-import updated FBX clip(s) into Unreal via `MorphRig/tools/import_to_unreal.py`.
