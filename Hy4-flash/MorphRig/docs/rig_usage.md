# Rig usage guide — Operative

## Objects

* `Operative_Rig` — exportable deformation skeleton (80 bones). All 96 named
  body actions live here; `root` is the single stable root and is independent
  of `pelvis`.
* `Operative_Controls` — animator rig (16 controls, not exported). Its bones
  drive the deform rig through constrained influence properties:
  * `ik_blend` — arm and leg IK targets (`CTRL_ik_hand_L/R`, `CTRL_ik_foot_L/R`)
    with elbow/knee poles (`CTRL_pole_elbow_*`, `CTRL_pole_knee_*`).
  * `fk_blend` — FK matching controls for torso/head.
  * `face_blend` — face control driver.
  * `CTRL_finger_L/R` — curl/spread; individual phalanges remain directly
    keyable on the deform rig for prop contact.
  * `CTRL_look` — gaze target; `CTRL_global` — global transform.
* `Operative_LOD0/1/2` — skinned meshes; LOD1/2 are hidden by default in the
  source scene and supplied as separate FBX/Unreal assets.

## Key conventions

Blender: +Z up, character faces −Y, metres, scale 1.0. Unreal: +Z up, +X
forward, centimetres; FBX export uses −Z forward / Y up and import scale 1.0.
Standing height is 1.80 m (182.8 cm bounds include the hair and prop accents).

## Posing workflow

1. Select `Operative_Controls`, set `ik_blend` / `fk_blend` as desired.
2. Move IK/pole/FK/face controls; the deform rig follows through constraints.
3. Run `blender -b source/Operative.blend -P tools/bake_from_controls.py -- <name> <frames>`
   to bake the control pose into a named deform action.
4. The original editable key poses are the generator functions in
   `tools/lib_anim.py`; `tools/build_blend.py` rebuilds every action from them.

Reset: `blender -b source/Operative.blend -P tools/reset_pose.py -- --save`
clears all bone transforms, morph values and the active action. In the packaged
showcase, press `Esc` or run `morph.reset`.

## IK / FK and contact

IK chains are two-bone (upperarm+forearm, thigh+shin) with pole vectors. The
foot/heel pivots are `foot_*` and `toe_*` bones; foot roll is keyed on those
bones in all locomotion clips. Pose matching is performed by aligning the IK
control to the current deform wrist/ankle before enabling `ik_blend`; the bake
script preserves the matched pose across the influence switch.

## Deformation notes

* Shoulder, elbow, wrist, hip, knee, ankle and finger joints have dedicated
  extra loft rings and blended two-bone weights; volume preservation is enabled
  on the Armature modifier.
* Twist bones (`upperarm_twist_*`, `forearm_twist_*`, `thigh_twist_*`,
  `shin_twist_*`) support torque distribution; export actions key their parents.
* Armor is intentionally rigid to single bones; flexible underlayers use
  smooth two-bone blends.
* Demonstrated demanding poses are present as named actions: `melee_1..3`
  (overhead/reverse reach), `reload`, `deploy`, `kneel` portion of
  `knockdown_front`/`getup_front`, `cast_self` (crossed-arm reach),
  `victory` (large torso twist and overhead reach), `prone_*` (planted
  support) and `aim_*` (stable wrists/shoulders).

## Face and props

Eye direction: `eye_L`, `eye_R` bones. Eyelids: `eyelid_up_*`, `eyelid_lo_*` and
`blink_L/R` shape keys. Brows, cheeks, jaw, lips, tongue and visemes are
available as both shape keys and face bones. The speech performance uses both
channels so the facial motion survives FBX import into Unreal.

Props are skinned to `emitter_L`, `blade_R`, `cell` and `beacon` bones. The
blade's `blade_extend` shape key drives retraction; `reload` and `deploy` key
the cell/beacon bones for believable hand contact. Sockets and offsets are
listed in `docs/skeleton_and_sockets.json`.

## LODs

LOD0/1/2 are independently generated lofts with progressively reduced ring and
latitude counts, identical skeleton, material slots and morph-target names.
They are separate assets in Unreal and are swapped at runtime with `morph.lod`
(or `L`); `USkeletalMeshComponent` keeps the same animation asset across swaps.
