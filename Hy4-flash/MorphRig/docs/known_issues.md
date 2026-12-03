# Remaining issues (reported honestly)

1. **60 FPS target not met in this sandbox.** Warmed-up Vulkan SM6 runs at
   1920×1080 on the exposed XWayland display measured roughly 13–23 FPS with
   one Operative and 15–23 FPS with ten. The packaged client, GPU, driver and
   frame-time logs are real (see `build/Linux/performance/`); the display is a
   virtual XWayland session and the scene uses three directional lights with
   virtual shadow maps. No frame generation or quality-inflating tricks were
   used. On a native session the same asset would need a scalability pass.
2. **Runtime layering is approximate.** The packaged state machine plays one
   full-body AnimSequence at a time through `UAnimSingleNodeInstance`. Aim and
   upper-body attack behavior is delivered as authored full-body/upper-body
   clips and 9 aim poses, not as a live multi-node AnimGraph blend. Edits to
   layering weights therefore require rebaking combined clips in Blender.
3. **Facial morph animation is not driven by the imported AnimSequences.**
   All 26 morph targets import correctly into Unreal and are individually
   controllable (`morph.face`, `morph.facepreset`), and equivalent face-bone
   motion is baked into every clip. Interchange did not import the paired
   shape-key take curves, so viseme playback in the packaged client is driven
   by the face bones rather than by morph curves.
4. **Face is intentionally stylized.** The close-up shows a low-poly,
   procedural face with a visible jaw-shell intersection and simple eyebrow
   strips. It is readable and expressive but not photoreal; no stock head was
   used.
5. **Foot contacts are procedural.** Locomotion uses synchronized sinusoidal
   gait rather than runtime IK against the ramp/steps, so some minor skating
   can appear at 20° slope/20 cm step transitions. Ground adaptation is
   demonstrated through the showcase geometry and step-clip IK poses, not a
   full runtime foot-placement solver.
6. **Root-motion dash translation is authored in the clip** and the showcase
   logs it, but the packaged demo does not move the pawn capsule because the
   demonstration controller intentionally keeps the character centered for
   inspection; integration rules are documented in the manifest.
7. **The eSpeak NG voice is synthetic and deliberately flat.** The 17.78 s
   line, transcript and word/viseme alignment are original and synchronized;
   voice quality is not the animation deliverable.
