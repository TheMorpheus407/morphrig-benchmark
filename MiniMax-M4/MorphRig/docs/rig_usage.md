# MorphRig rig usage

Concise guide to the Operative control rig in `source/Operative.blend`.
The authoritative bone/socket list is `docs/skeleton_and_sockets.json`; the
Blender <-> Unreal contract is `docs/asset_contract.md`.

## 1. What is in the .blend

| Object | What it is |
|---|---|
| `OperativeRig` | the animator control rig (control + mechanism bones, custom shapes). Never exported. |
| `armature` | the export skeleton: 102 bones (91 deform, 9 socket, 2 prop), `root` on top. Hidden from render. |
| `LOD0_Operative`, `LOD1_Operative`, `LOD2_Operative` | the three skinned LOD meshes, all bound to `OperativeRig` and stacked on the same origin. Hide two of them in the Outliner to inspect one. |
| `PropCell`, `PropBeacon` | power cell and beacon props (skinned to the prop bones for Blender playback). |
| text block `morphrig_rig_tools.py` | the sidebar panel and operators (section 5). |

Actions (30 FPS, Blender metres, Z up, character faces -Y, left = +X):

| Action | Target | Content |
|---|---|---|
| `<id>` | `OperativeRig` | editable control keys and custom properties for the clip `<id>`. Unkeyed channels hold one constant rest key, so switching actions never leaves a stale value. |
| `<id>__export` | `armature` | baked deform-bone keys; this is what the FBX takes are written from. Every channel of every bone is keyed (animated channels per frame, the others pinned to rest), so the action is self-contained. |
| `face_<channel>` / `face_<channel>__export` | both | 31-frame sweep from the channel minimum to its maximum on a default-pose body; every bone is keyed, so the take is self-contained. |
| `additive_base` / `additive_base__export` | both | the reference pose the four `hit_*` additive clips are authored against (`idle_combat` frame 0). |

## 2. Enabling the panel

Open the Text Editor, select `morphrig_rig_tools.py` and press **Alt+P** once
(or enable *Edit > Preferences > Save & Load > Auto Run Python Scripts*). The
panel appears in the 3D Viewport sidebar (**N**) under the tab **MorphRig**.

## 3. Control bones

Select `OperativeRig`, enter Pose Mode. Everything is driven from `ctrl_*`
bones; `mch_*` bones are mechanism helpers and are not keyed by hand.

**Global and torso**

| Bone | Use |
|---|---|
| `ctrl_root` | translation, yaw and uniform scale of the whole character. Scale here scales everything below it. |
| `ctrl_pelvis` | centre of gravity; child of `ctrl_root`, so root and pelvis move independently. |
| `ctrl_spine_01`, `ctrl_spine_02`, `ctrl_spine_03` | articulated spine (`03` is the chest). |
| `ctrl_neck`, `ctrl_head` | neck and head. |
| `ctrl_look` | look-at target. Property `look_w` (0..1, default 0) aims the head at it; the neck follows at 0.4 of the weight. |
| `ctrl_face` | carries the 31 face channel properties (section 4). |
| `ctrl_hair_01..03`, `ctrl_cable_01..03` | ponytail and cable chains: plain FK, to be keyed, baked or simulated. |
| `ctrl_devices` | carries the blade / cell / beacon properties. |
| `ctrl_beacon_world` | where the deployed beacon sits, in root space. |

**Arms** (`s` = `l` or `r`)

| Bone | Use |
|---|---|
| `ctrl_clavicle_s` | shoulder girdle. |
| `ctrl_upperarm_s`, `ctrl_lowerarm_s`, `ctrl_hand_s` | FK chain. |
| `ctrl_hand_ik_s` | IK wrist target. Property `ik` (0..1, default 1) blends FK -> IK. |
| `ctrl_elbow_pole_s` | elbow pole vector. |
| `ctrl_fingers_s` | carries the finger properties. |

**Legs**

| Bone | Use |
|---|---|
| `ctrl_thigh_s`, `ctrl_calf_s`, `ctrl_foot_s`, `ctrl_ball_s` | FK chain. |
| `ctrl_foot_ik_s` | IK foot target. Properties: `ik` (0..1, default 1), `heel_lift`, `toe_lift`, `toe_bend`. |
| `ctrl_knee_pole_s` | knee pole vector. |

**Automatic deformation** (nothing to key): forearm twist extraction
(33 % / 66 % on `lowerarm_twist_01/02`), `shoulder_def` follows the upper arm
and `hip_def` follows the thigh at 0.45 influence, foot roll pivots
(`mch_heel` -> `mch_ball` -> `mch_ankle` is the leg IK target; `mch_toe`
keeps the toes flat during a heel lift).

## 4. Custom properties

All properties live on control bones and are keyed like transforms.

**`ctrl_hand_ik_s` / `ctrl_foot_ik_s`**

| Property | Range | Meaning |
|---|---|---|
| `ik` | 0..1 | 0 = FK controls drive the limb, 1 = IK target drives it, in between blends. |
| `heel_lift` | 0..1 | roll over the ball of the foot, up to 60 deg. |
| `toe_lift` | 0..1 | rock back over the heel, up to 35 deg. |
| `toe_bend` | 0..1 | toes bend against the floor during a heel lift, up to 50 deg. |

**`ctrl_fingers_s`** (15 finger bones per hand, driven)

| Property | Range | Meaning |
|---|---|---|
| `curl` | 0..1.3 | all four fingers curl (default 0.15). |
| `thumb` | 0..1.3 | thumb curl (default 0.15). |
| `spread` | -1..1 | finger spread. |
| `thumb_opp` | -1..1 | thumb opposition toward the palm. |
| `index`, `middle`, `ring`, `pinky` | 0..1.3 | per-finger curl offset. |
| `<finger>_01`, `_02`, `_03` | -1..1 | per-phalanx adjustment, for prop contact. |

**`ctrl_devices`**

| Property | Range | Meaning |
|---|---|---|
| `blade` | 0..1 | forearm blade: 0 retracted, 1 extended (`blade_01` moves 0.25 m along its local +Y). |
| `cell_in_hand` | 0..1 | power cell moves from the forearm slot to the left palm grip. |
| `beacon_in_hand` | 0..1 | beacon moves from the hip dock to the left hand. |
| `beacon_deployed` | 0..1 | beacon moves to `ctrl_beacon_world`. |

**`ctrl_face`** - 31 channels driving 22 face bones. Ranges are 0..1 unless noted.

| Group | Channels |
|---|---|
| Eyes | `eye_l_yaw` (-1..1), `eye_l_pitch` (-1..1, eyelids follow), `eye_r_yaw`, `eye_r_pitch` |
| Lids | `blink_l`, `blink_r`, `squint_l`, `squint_r` |
| Brows | `brow_up_l/r`, `brow_down_l/r`, `brow_inner_up_l/r`, `brow_outer_up_l/r` |
| Cheeks | `cheek_raise_l`, `cheek_raise_r` |
| Jaw | `jaw_open`, `jaw_side` (-1..1) |
| Lips | `lip_upper_raise`, `lip_lower_drop`, `lip_corner_l` (-1..1), `lip_corner_r` (-1..1), `lip_width` (-1..1), `lip_pucker`, `lip_funnel`, `lips_press` |
| Tongue | `tongue_up`, `tongue_down`, `tongue_out` |

Presets (channel -> weight tables, also in `docs/face_rig.json`):
expressions `expr_neutral`, `expr_joy`, `expr_anger`, `expr_concern`,
`expr_surprise`, `expr_pain`, `expr_focus`; visemes `vis_sil`, `vis_PP`,
`vis_FF`, `vis_AA`, `vis_EE`, `vis_OO`, `vis_TH`, `vis_DD`, `vis_KK`,
`vis_CH`, `vis_RR`. The viseme set is this project's own mapping, not a
proprietary standard; see `source/generators/rig_def.py` for the exact weights.

## 5. Panel and operators

| Button | Operator | Effect |
|---|---|---|
| Reset Pose | `bpy.ops.morphrig.reset_pose()` | every control bone transform and every custom property back to rest. |
| Arm/Leg IK slider | - | the `ik` property of the limb. |
| to FK | `bpy.ops.morphrig.match(side="r", limb="arm", to_fk=True)` | copies the solved IK pose onto the FK controls, then sets `ik` = 0. |
| to IK | `bpy.ops.morphrig.match(side="r", limb="arm", to_fk=False)` | puts the IK target on the FK end bone, places the pole beyond the FK elbow/knee, then sets `ik` = 1. |
| Face preset | `bpy.ops.morphrig.preset(name="expr_focus")` | zeroes all face channels, then applies the preset or viseme. |
| Look-at weight | - | `look_w` on `ctrl_look`. |

The panel also exposes heel lift / toe lift / toe bend, finger curl / thumb /
spread / thumb opposition and the four device properties.

## 6. Editing a pose and rebaking

1. Open `source/Operative.blend`, select `OperativeRig`, Pose Mode.
2. Pick the clip's action `<id>` in the Action Editor (the `__export` actions
   belong to `armature` and must not be edited by hand).
3. Change keys, save the .blend.
4. Rebake the deform keys and FBX takes from the saved file:

   ```bash
   blender -b source/Operative.blend -P tools/rebake_blend.py -- [--clips a,b] [--no-fbx] [--save]
   ```

   `--clips` limits the rebake, `--no-fbx` skips the FBX takes, `--save`
   writes the updated `__export` actions back into the .blend. The tool
   evaluates the Blender rig (constraints and drivers) for every frame, so the
   exported keys are what the rig produces, not what the authoring solver
   intended.

To regenerate everything from the generators instead (geometry, textures,
rig, all clips, manifests):

```bash
python3 source/generators/textures.py --out source/textures --export export/textures --report docs/texture_report.json
blender -b --factory-startup -P tools/export_and_bake.py -- [--clips a,b] [--no-fbx] [--no-save] [--blend FILE] [--report FILE]
```

## 7. Notes and limits

* The rig is the bake source of truth. Residual differences between the
  authoring solver and the Blender rig are small (up to 2.65 deg on
  `shoulder_def`, 2.16 deg on `hip_def` and 0.75 deg on the forearm twist bones
  over the full clip set; 0.56 / 0.22 / 0.06-0.13 deg on the static test poses)
  and are listed in `docs/known_issues.md`.
* To inspect a baked take, assign `<id>__export` to `OperativeRig` and mute the
  constraints and drivers (`rig.set_rig_live(ob, False)`). Run **Reset Pose**
  before going live again: the deform bones keep the baked keys otherwise, and
  the partial-influence follow bones would blend them into the live pose.
* Authored clips keep every limb in one mode (IK or FK) for the whole clip;
  the `ik` blend is an animator convenience, not a baked transition.
* `ctrl_root` scale is for layout only. The export is always written at
  scale 1 and 1.80 m.
* Baked clips never set `look_w`; the look direction is written into the neck
  and head keys instead, so a clip cannot be pulled around by a leftover
  look-at target.
* The animation DSL (`source/generators/pose.py`, `clips_*.py`) is a separate
  authoring path; see `source/generators/CLIP_AUTHORING.md`.
