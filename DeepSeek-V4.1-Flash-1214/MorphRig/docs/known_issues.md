# MORPHRIG — Known Issues and Limitations

Honest list of everything known to be incomplete, approximate, or environment-dependent in this
delivery. Everything below was observed during production; no item is hidden from the showcase.

## 1. Art / model quality

* **Stylized procedural look**: the Operative is authored entirely from procedural primitives
  (lofted body parts, ellipsoid/box/cylinder armor, sphere/ellipsoid eyes, simple teeth/tongue
  geometry). It reads clearly as a cyberpunk operative with a cybernetic left forearm, emitter,
  blade, power cell, beacon and ponytail, but facial anatomy, hands and cloth folds are simplified
  and more "stylized mannequin" than semi-realistic hero quality. Skin shading is a single base/normal/ORM
  texture set without subsurface scattering or wrinkle maps.
* **Hair** is a stylized helmet/swept cap geometry plus a 3-bone ponytail tube; it is not strand-based
  hair and the hairline is hard.
* **Cloth/armor intersections** can be seen at extreme poses (e.g. deep squat / kneeling) where
  rigid knee/shoulder plates meet the flexible suit mesh; these are separate fitted pieces rather than
  simulated cloth. No permanent open seams or inverted faces were observed in the delivered poses.
* **Mouth interior** is a closed bag with teeth/tongue primitives; no visible head holes in the
  inspected dialogue frames, but smile/funnel extremes are lower-fidelity than a sculpted face.

## 2. Rig / skinning / animation

* **Baked FK actions only at runtime**: all 96 delivered clips key the 67 deform bones at 30 FPS.
  The Blender IK/FK, foot-roll, pole, look-at and finger controls are authoring tools; they are not
  live constraints in Unreal and `rig_controls.py` operators (finger curl/spread, twist correction,
  look-at, secondary bake, IK/FK toggles) must be run in Blender before exporting. Switching IK/FK
  and foot roll generate/overwrite pose keys manually; they are not persistent live rig states for
  every control, and custom-property sliders are not animation channels in the delivered actions.
* **Corrective Smooth modifier** on LOD0 is Blender-only (not exported to FBX/Unreal). Shoulder/hip
  volume at extreme reach/twist relies on skin weights, twist helper bones and authored motion.
* **LOD1/LOD2** keep the same skeleton, materials, UVs and shape keys, but their shape keys are
  decimated copies of LOD0 (shown at 52% and 27% triangle counts) so facial deformation at LOD2 is
  softened; and they are static decimated meshes, not re-topologized LODs.
* **Foot contact on slope/steps**: the showcase room adapts actor height/pitch/roll analytically
  from an analytic 20° ramp and 20 cm step field, but there is no runtime per-foot IK planting
  solver; feet conform through the authored clips and actor tilt, so some foot sliding on the ramp
  and step edges is possible, especially at high playback rates or diagonal speeds. Stairs are
  approximated as a height field across the five steps (the actor takes each step's height, not an
  animated stair ascent).
* **In-place motion vs capsule**: locomotion clips are in-place; the showcase translates the actor
  in its facing frame at 150/400/650 cm/s. There is no physics character movement/capsule sweep
  against walls or furniture (the capsule is collision-disabled); the room floor/walls are visual
  plus the analytic ground field, and the actor is clamped to room bounds.
* **Root motion**: `dash_*` root-motion clips contain 2 m root translation and the showcase actor
  integrates that displacement over clip time. In a game project you must enable root motion on
  those AnimSequences/montages (or read `root_motion_vector_m` from the manifest as done here);
  only the four `dash_*` clips are root motion, per the inventory.
* **Playback rate** is limited to 0.5×–1.5× (`[`/`]`). At 1.5× fast locomotion contacts stretch and
  at 0.5× steps look slow; state machine stability and marker timing remain consistent, but foot
  contact accuracy degrades as allowed by the spec.
* **Context states**: stun, sleep, knockup, knockdown, getup, death and respawn are fully wired.
  The SPEC §8 clarification states fear/charm/taunt reuse existing travel/face states and
  stasis/silence/disarm are host-gameplay modifiers; in the showcase, stasis is demonstrated by
  `P` pause and fear/charm/taunt have no dedicated demo keys (they reuse the delivered clips and
  face curves). Silence/disarm are not toggled by a showcase key; the controller funnels all
  ability requests through `TriggerRanged/TriggerMelee/TriggerCast`, so a host can gate them there.
* **Browser playback**: the animation browser plays every clip, but clips authored as layered
  upper-body overlays play over combat idle when picked, and some clips that are half of a compound
  sequence (e.g. `channel_loop`, `charge_hold`, `uplink_loop`) play standalone rather than entering
  the full mode; use the dedicated keys for full state-machine behaviour.
* **Dialogue alignment** is word/phrase/viseme-event based (28 words, 119 viseme windows) rather
  than frame-exact phoneme curves; some transitions at word boundaries are approximated.

## 3. Unreal integration

* **Extra root bone**: the FBX armature object imports as an extra skeleton root `Operative_Rig`
  above `root` (68 skeleton bones vs 67 Blender deform bones). Retargeting to another UE skeleton or
  using the mannequin hierarchy was not tested. Bone names retain `.` from Blender; Unreal converts
  them to `_` on import (e.g. `hand.L` → `hand_L`), and the C++ code looks up the Unreal names.
* **Materials**: simplified PBR graphs built by the import script (BaseColor/Normal/ORM/Emissive
  textures); no UE Substrate-specific authoring, no parallax, no detail normal blending beyond the
  generated texture sets. `used_with_morph_targets=True` is required on skin/hair/eye/mouth materials
  or Unreal falls back to Default Material for morphing meshes; the import script sets it and the
  delivered assets were fixed.
* **No skeleton/bone debug overlay in the packaged client**: "overlays where supported" is implemented as
  the optional team icon marker above the head, the custom-depth stencil values (1/2) set on the
  Operative, and the HUD state/clip/marker display; there is no bone-line or control-rig drawing in
  the Unreal showcase (inspect the editable rig in Blender with `rig_controls.py`).
* **No dedicated outline post-process material**: the HUD team icon and the optional floating
  3D team marker above the head (`O` key, different shape per team) provide the non-colour
  distinction. `SetRenderCustomDepth` stencil values 1/2 are set on the Operative, but without a
  post-process outline material that custom-depth pass alone does not visibly draw an outline.
* **Showcase gamemode**: default pawn is null and input is implemented in `AMorphRigPlayerController`
  polling `WasInputKeyJustPressed`/`IsInputKeyDown` with hard-coded key bindings; no Enhanced Input
  assets, remapping UI, gamepad support or mouse look. The packaged client's `Input` is keyboard-only.
* **No Windows packaging** (not required); source avoids Linux-only runtime logic, but only Linux
  was built and tested.
* **Unreal editor import pipeline** relies on `UnrealEditor-Cmd -run=pythonscript` and the
  Interchange FBX importer of 5.8.3; running the import again recreates `/Game/Operative` and can
  take several minutes on a loaded host.

## 4. Performance measurement environment

* **Shared-host contention**: during final capture the reference host had a load average around
  90–130 on 32 threads from other tenants. Under that contention the GPU was mostly idle while the
  game tick was starved, and measured frame rates in `docs/performance_report.md` are far below the
  60 FPS target. The same project measured ~18 fps at 1920×1080 earlier in the session under load
  ~85 and much higher when the host was quieter (null-RHI mode >1500 fps). The 60 FPS target at
  1920×1080 on an unloaded RTX 5090 host could not be confirmed under these conditions; actual
  numbers, settings, warm-up protocol and host load are reported honestly in the performance report.
  The showcase uses direct lighting, no Lumen/ray-tracing/VSMs, 3 LODs and 8 materials so its GPU
  cost is small; the measured bottleneck is host CPU scheduling contention, not GPU utilization.
* **Vulkan/Xvfb screenshots**: external X11 screen capture (`spectacle`) of the packaged client's
  Vulkan swapchain on the provided virtual display returned a black 3D region with HUD visible,
  while the engine's own `-AutoShot` screenshot path renders the full scene correctly. Presentation
  videos are therefore Cycles renders of the delivered source asset (clearly labelled), not UE
  screen recordings; real-time verification uses `-AutoShot` captures and logs.

## 5. Presentation videos

* `turntable.mp4`, `motion_showcase.mp4` and `face_performance.mp4` are offline Cycles renders of
  `source/Operative.blend` (same geometry, rig, actions and textures as the Unreal import, but with
  Cycles lighting and close-up framing), labelled as such in the videos. They are not captures of
  the Unreal viewport; the Unreal look is verified separately by `-AutoShot` stills.
* The `face_performance.mp4` audio is the eSpeak NG synthesized voice (robotic formant voice); the
  spec notes voice quality itself is not the deliverable. The video is 15.24 s long, 30 FPS,
  1280×720; video timeline has 458 frames (15.233 s clip).
* Caption overlay uses the host DejaVu Sans font discovered via `/nix/store/*dejavu-fonts*` or
  `fc-match`; re-encoding on a machine without DejaVu Sans will still produce the videos but without
  caption text (the script tolerates a missing font).
