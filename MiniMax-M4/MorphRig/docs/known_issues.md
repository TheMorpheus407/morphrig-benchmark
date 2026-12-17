# Known issues and limitations

Everything here was found while inspecting the real output (renders, baked
keys, checker output, Unreal import and the packaged client). Items that were
fixed are not listed; the fixes are in the generator history.

## 1. Animation authoring DSL (`source/generators/pose.py`, `clips_*.py`)

* `HAND_NEUTRAL["r"]` is a left-handed frame and `wrist_from_rot` returns
  `degrees(-c)`. Both are wrong in isolation, but every clip module was
  written around them. A corrected version was verified (hand round-trip error
  82 deg / 90 deg -> 0.000 deg) and then deliberately **not** applied, because
  changing them would invalidate all 96 authored clips. Fixing them means
  re-authoring the clips, not just re-baking.
* `clips_combat.L1` / `L2` are rounded (0.280 / 0.255 m against the true
  0.280179 / 0.255783 m). The melee clips therefore aim the forearm about
  0.3 deg off the exact solver solution; the aim grid uses the true lengths.
* Leg `foot` targets are in root space, like `pelvis` and a `space="root"` arm
  target; they are not relative to the pelvis. A clip that keeps a foot planted
  in the world while the root moves or yaws maps the world point with
  `clips_common.world_to_root()`.
* `pose.blend()` snaps discrete fields (IK/FK switches, device flags) at the
  midpoint of a blend and cannot resolve an IK <-> FK switch inside one clip.
  Authored clips therefore keep every limb in one mode.
* `pose.solve` parents `prop_beacon` to the palm socket, so a beacon that is
  "deployed" in the solver is still upright and world-placed only through the
  Blender rig's `beacon_deployed` property.
* The nine aim poses and the two dead poses use `dur = 1/30` so that they bake
  to exactly one frame.

## 2. Solver against the Blender rig

The clips are authored with an analytic solver and then baked by evaluating
the Blender rig, which is the source of truth for the export. The rig does not
reproduce the solver exactly on the follow bones:

| Bone | Largest difference seen |
|---|---|
| `shoulder_def_l/r` | 2.65 deg right (`sleep_start`), 2.54 deg left (`getup_back`); 0.56 deg on the static test poses |
| `hip_def_l/r` | 2.16 deg (`pivot_l180` / `pivot_r180`); 0.22 deg on the static test poses |
| `lowerarm_twist_01/02` | 0.75 deg (`getup_back`); 0.06-0.13 deg on the static test poses |
| `foot_l/r` | 0.22 deg (the dash clips) |

The static figures are `source/generators/test_rig.py` (stand, combat, mixed and
FK poses); the larger ones are the maximum over every frame of all 96 clips.
Positions agree to 0.475 mm at worst (the dash clips) and limb lengths to
0.001 mm. The exported keys are self-consistent (they are what the rig produced),
so this only matters if someone compares the solver against the .blend.

`tools/check_fbx_takes.py` closes that loop on the shipped files: it re-imports
every `export/animations/<id>.fbx` and compares all 102 bones frame by frame
with the solver, with limits of 1.0 mm and 3.0 deg set above these residuals.

## 3. Spoken performance (`dialogue`)

* The jaw aperture is scaled by the RMS envelope of the recording, so loud
  vowels open wider than the phone table alone would; the checker measures a
  correlation of 0.51 between jaw aperture and the audio envelope.
* Phone times inside a word are interpolated with per-class duration weights;
  they are accurate to roughly +-40 ms, not to the frame.
* `vis_TH` (tongue to teeth) is hard to tell apart from /s/ and /z/ at game
  camera distance, and `vis_FF` has no teeth channel, so the lower lip does
  not visibly touch the upper teeth.
* `tools/tts/make_dialogue.py` re-renders the audio with an unseeded decoder.
  A re-run changes the waveform and the alignment; the clip re-times itself
  from the new alignment, but the gesture and emotion beats were authored
  against the delivered timings and should be re-reviewed.

## 4. Head and face appearance

* The face is stylised, not semi-realistic: the nose has little nostril
  definition, the ear is a simple shape and the jaw is fairly blocky.
* The hair is a solid cap with strand normals, not hair cards or alpha
  strands. It reads as a short cut with a hard edge at the hairline.
* The lips carry a strong vertical striping pattern from the procedural lip
  texture; it is visible in close-up.
* The upper teeth do not move (there is no teeth channel); `vis_FF` and the
  closed-lip poses rely on the lips alone.

## 5. Textures and materials

* All five materials are painted procedurally (height field -> normal map,
  per-vertex ambient occlusion, analytic masks). There is no sculpt or
  photographic source, so skin has no pore-level detail.
* The triangle budgets are used conservatively: LOD0 is 26,640 of 80,000
  triangles, LOD1 13,866 of 40,000, LOD2 8,975 of 20,000.
* The measured mesh bounding box is 1.812 m, not 1.800 m: the skin top sits
  6 mm above the 1.80 m design stature and the hair cap adds another 6 mm.
  Unreal therefore reports 181.20 cm for the skeletal mesh. The feet are at
  z = 0.000 and no import-scale repair is involved; the numbers come from
  `tools/check_geometry.py` and the Unreal import log.
* LOD1 and LOD2 are generated with a lower detail parameter (fewer segments,
  strided hair columns), not by decimating LOD0.

## 6. Rig and skinning

* The face is bones only (22 bones, 31 channels); there are no shape keys and
  no corrective shapes. Brows and cheeks are translation-only bones.
* Eyelids follow eye pitch but not eye yaw.
* Skinning uses at most 5 influences per vertex (the limit is 8).
* The `ik` property blends FK and IK, but no authored clip uses a mid-clip
  switch; the "to FK" / "to IK" buttons are for manual work.

## 7. Build environment

* The Unreal engine tree is read only, so every UBT call needs
  `-NoHotReloadFromIDE` and the automation tool needs the two workarounds
  described in `docs/ue_notes.md`.
* `nix-shell` cannot be used on this host (read only `/nix/store`), so the
  speech synthesis tool is downloaded by `tools/tts/make_dialogue.py` into
  `tools/tts/_vendor/`. Only the voice model is shipped; the Piper binaries
  are re-downloaded (URL and checksum in `docs/THIRD_PARTY_ASSETS.csv`).
* EEVEE is not usable headless on this host; every render in this delivery was
  made with Cycles.
* Blender 5.1 prints deprecation warnings for `World.use_nodes` and
  `Material.use_nodes`; they are harmless.
* The working disk was at 96 % use during production.
* An Unreal commandlet that does not pass `-nullrhi` takes 25-30 GB of VRAM on
  this host, and a Cycles render started while one is running fails with
  "System is out of GPU memory". `tools/build_linux.sh` passes `-nullrhi` to
  every commandlet, and `tools/render_showcase.py` retries a frame that failed
  for that reason.

## 8. Presentation videos

* `presentation/*.mp4` are rendered offline with Blender Cycles from the
  delivered LOD0 asset (same mesh, textures and baked rig as `export/`).
  They are labelled as such in the video and are not a capture of the packaged
  client; the packaged client's own frame capture is in
  `unreal/Saved/Logs/` (see `docs/build_and_import_instructions.md`).
* The 96-entry grid in `motion_showcase.mp4` plays each clip time-compressed
  to 1.2 s, so it shows coverage and motion type, not timing.
* The 59-clip montage at the start of `motion_showcase.mp4` plays the first
  1.5 s of each clip, so clips longer than that are excerpts there (the caption
  says `excerpt: first N of M frames`). Loops whose whole cycle fits in 1.5 s
  are repeated a whole number of times so the cut back to frame 0 is seamless,
  and one-shots hold their final pose for the remaining frames.
* The motion and face videos are 1280x720; only the turntable is 1920x1080.

## 9. Unreal integration

See `docs/ue_notes.md` (import conventions and Unreal-side limitations) and
`unreal/README.md` (controls, command line switches).
