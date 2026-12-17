# Clip authoring guide (MorphRig animation source)

All animation is authored in Python with a small DSL. No Blender is needed to
author or check a clip; the Blender rig only replays the control-bone keys the
solver produces and bakes them to the deform skeleton.

Files (all in `source/generators/`):

| File | Purpose |
|---|---|
| `pose.py` | `Pose` (high-level parameters), `solve(pose)` (analytic FK/IK), `blend(a, b, t)` |
| `clipdef.py` | `Clip` (keys, procedural layer, events), easing helpers `kf`, `bell`, `pulse`, `smooth` |
| `clips_common.py` | base poses `stand()`, `combat()`, `gait()`, breathing, blink, direction helpers |
| `clips_<group>.py` | the clips themselves (one file per authoring group; they register on import) |
| `preview_stick.py` | stick-figure contact sheets: `python3 preview_stick.py <id> out.png 12 front,side 6` |
| `../tools/check_clips.py` | inventory / duration / loop / reach / foot-speed / planted-foot slide / pelvis world path / event checker |

## Conventions

Metres, Z up, the character faces **-Y**, character LEFT is **+X**. Root space
is the character's own space (moves and yaws with `root`). Everything below the
root is authored in root space; the root bone itself carries `root` and `root_yaw`.

Authoring rotations are `(pitch, yaw, roll)` in degrees:
pitch > 0 tips forward/down (about +X), yaw > 0 turns toward the character's
left (about +Z), roll > 0 leans toward the character's left (about +Y).

## Pose fields

```python
p = Pose()                       # neutral standing A-pose
p.set(pelvis=(0, 0, -0.05), spine=(10, 0, 0))
```

| Field | Meaning |
|---|---|
| `root=(x,y,z)`, `root_yaw` | root motion (only dash clips translate; turn/pivot clips use `root_yaw`). In-place clips keep `root=(0,0,0)`. |
| `pelvis=(x,y,z)` | pelvis offset from rest in root space (rest hip height 0.93 m) |
| `pelvis_rot`, `spine`, `neck`, `head` | (pitch, yaw, roll); `spine` is the total bend spread over the three spine bones |
| `look=(x,y,z)`, `look_w` | root-space look-at target blended by `look_w` (head and neck follow) |
| `clav_l`, `clav_r` | (elevation, protraction) degrees |
| `arm_l`, `arm_r` | see below |
| `leg_l`, `leg_r` | see below |
| `fingers_l`, `fingers_r` | `curl` (all four fingers), `thumb`, `spread` (-1..1), `thumb_opp`, per finger `index`/`middle`/`ring`/`pinky`, per phalanx `index_01`..`pinky_03` (-1..1) |
| `face` | dict of the 31 face channels (`skeleton_def.FACE_CHANNELS`) |
| `blade` | 0 = retracted, 1 = extended |
| `cell` | `"forearm"` (docked in the right forearm), `"hand_l"`, `"hand_r"` |
| `beacon` | `"dock"`, `"hand_l"`, `"hand_r"`, or `"world"` with `beacon_pos=(x,y,z)` (root space) and `beacon_yaw` |
| `hair`, `cable` | three (pitch, yaw, roll) local rotations each for baked secondary motion (usually left at zero: the game simulates it) |

### Arms

```python
arm_l = dict(mode="ik", hand=(0.25, -0.30, 1.20), space="root", pole=(0.5, 0.7, -0.5), wrist=(flex, dev, twist))
arm_l = dict(mode="ik", hand=(0.20, -0.35, 0.10), space="chest", rot=(0, 0, 0))   # palm down, fingers forward
arm_l = dict(mode="fk", fk=((0.13, -0.3, -1.0), 40.0, -8.0))                    # (direction in chest space, elbow bend, twist)
```

* `hand` is the **wrist** position. `space` is `"root"`, `"pelvis"`, `"chest"` (origin at the
  chest joint, 1.29 m high; shoulders are about (±0.185, 0, 0.165) there) or `"head"`.
  Chest-space targets follow the torso, which is what you want for gestures.
* `pole` is the direction the elbow points (same space as `hand`).
* `rot` is an absolute hand orientation relative to the neutral hand (fingers
  forward, palm down), in `rot_space` (defaults to `space`). `wrist` is relative
  to the forearm: flex > 0 bends the palm toward the forearm, dev > 0 toward the
  thumb, twist about the forearm. A key that gives `rot` is converted to
  `wrist` when it is added, so hand orientation always interpolates in wrist space.
* Arm length shoulder to wrist is 0.535 m. Targets beyond reach are clamped
  (the checker reports it); keep targets reachable.

### Legs

```python
leg_l = dict(mode="ik", foot=(0.10, -0.20, 0.0), yaw=8, pitch=0, roll=0,
             heel_lift=0.0, toe_lift=0.0, toe_bend=0.0, pole=(0.14, -1, 0))
leg_l = dict(mode="fk", fk=((0.0, -0.3, -1.0), 30.0, 0.0), ankle=(0, 0, 0))
```

* `foot` is where the ankle would be with the foot flat, in **root space**: `z` is
  the sole height above the ground (0 = planted). Leg length hip to ankle is
  0.846 m and the rest pose has straight legs, so the pelvis must drop (about
  3-5 cm) before the knees can bend.
* A foot that has to stay planted in the world while the root translates or yaws
  is authored as a world point and mapped into root space with
  `clips_common.world_to_root(point, pose)` (the dash clips translate the root,
  the turn / pivot clips yaw it). The checker fails a clip whose planted foot
  slides or whose pelvis leaves its authored world path.
* `heel_lift` (0..1) pivots the foot about the ball (heel rises, toes stay flat);
  `toe_lift` pivots about the heel (toes rise); `toe_bend` curls the toes up in
  the air. `pitch` > 0 points the toes down about the ankle.
* `pole` is the knee direction in root space (default forward, slightly out).

## Clips

```python
c = Clip("walk_f", 0.8, form="loop", speed=150.0, direction=(0, -1), notes="...")
c.key(0.0, base_pose, pelvis=(0, 0, -0.05))      # first key
c.key(0.4, spine=(8, 0, 0))                      # inherits everything else from the previous key
c.key(0.8, ease="linear")                        # same pose again -> hold
c.add_layer(lambda t, p: add_breathing(p, t))     # procedural layer after interpolation
c.event("FootContactL", 0.0)
c.finish()                                       # loops: appends a copy of the first key at the end
```

* `form`: `"loop"`, `"one_shot"`, `"additive"`, `"pose"`. Poses have `dur=0` (1 frame).
* Duration is in seconds at 30 FPS; frame f is at t = f/30.
* `ease` applies to the segment arriving at that key: `linear`, `smooth`, `in`, `out`, `inout`, `hold`, `back`.
* Loops must close: the pose at `t = dur` equals the pose at `t = 0` (the checker verifies it).
* Additive clips (`hit_*`) start and end exactly on their `additive_base` pose
  (`combat()` = `idle_combat` frame 0) and only deviate in the reacting bones;
  legs and feet stay on the base so they layer over locomotion without snapping.
* `root_motion="root_motion"` clips (dash) translate `root` by 2.0 m.
* Events: see `docs/asset_contract.md` section 4 for the names; the checker
  knows the required ones per clip.

## Quality bar

* Every motion needs preparation, action and recovery; no frozen holds inside a motion.
* Feet that are planted must not slide: in an in-place locomotion loop the
  planted foot moves backward in root space at exactly the nominal speed
  (`speed` in cm/s), which `gait()` already does.
* Hands that touch something (cell, beacon, ground, chest) must actually reach it
  at the event time; check with the stick sheet and the reach warnings.
* Use the face: blinks, brow, eye direction and mouth shape belong in the layer
  or the keys; expression presets are in `rig_def.EXPRESSIONS`.
* Look at the contact sheets (`front,side` and `top` for anything involving
  yaw or root motion) before calling a clip done, then run the checker.

## Solver quirks you must work around (do not "fix" them in place)

These are wrong in isolation, but every clip in the project was authored
around them. Changing them changes the meaning of every existing clip, so a
fix means re-authoring all 96 clips. `docs/known_issues.md` section 1 has the
measured numbers.

* `pose.HAND_NEUTRAL["r"]` is a left-handed frame, and `pose.wrist_from_rot`
  returns `degrees(-c)`. Together they make the right hand round-trip
  correctly for the way the clips call them; used separately they are off by
  82 deg / 90 deg.
* `clips_combat.L1` / `L2` are rounded limb lengths (0.280 / 0.255 m instead
  of 0.280179 / 0.255783 m), which tilts the forearm about 0.3 deg in the
  melee clips. The aim grid uses the true lengths.
* `pose.blend()` snaps discrete fields at the midpoint and cannot resolve an
  IK <-> FK switch inside one clip.
* `pose.solve` keeps `prop_beacon` on the palm socket; the upright world prop
  exists only through the Blender rig's `beacon_deployed` property.
* Aim and dead poses use `dur = 1/30` so that they bake to one frame.
