# MORPHRIG — Operative VEX-7

Complete procedural cyberpunk character production deliverable: an original stylized adult
Operative authored in Blender 5.1.1, exported as FBX, integrated into an Unreal Engine 5.8.3
C++ showcase project, and packaged as a standalone Linux client.

* **Character**: Operative VEX-7 — 1.80 m stylized female cyberpunk operative. Left forearm is fully
  cybernetic (wrist emitter muzzle, retractable forearm blade, power-cell socket); right arm/hand is
  organic; expressive face with eyes, lids, brows, movable mouth, teeth and tongue; fitted suit,
  hard armor pieces, cyan/amber team accent material variants, ponytail secondary motion chain.
* **Props**: removable `PowerCell` (left forearm) and `Beacon` (left hip) are separate editable
  objects in `source/Operative.blend` and joined into the exported skinned mesh via prop bones.
* **Scale / axes**: source metres, Z-up, faces −Y, left +X; Unreal imports at 180.04 cm (facing +Y),
  showcase actor rotates the mesh −90° yaw so actor forward is +X.
* **Asset budgets**: LOD0 39,036 tris / LOD1 20,748 / LOD2 11,223; 8 material slots; max 5 bone
  influences per vertex (limit 8); max texture 1024 px (limit 4096); 67 deform bones
  (+ 17 non-exported controls = 84 in the .blend; 68 bones in the Unreal skeleton after the FBX
  armature node becomes an extra root bone `Operative_Rig`); 39 Unreal morph targets.
* **Motion**: 96 named entries (85 motion + 11 static poses; 30 loops, 51 one-shots, 4 additive
  hits, 11 poses), 30 FPS baked in place except 2 m root-motion `dash_*`; 96 matching `FACE_*`
  shape-key actions + 24 expression/viseme presets; event markers on every clip.
* **Speech**: original 15.24 s English line synthesized locally with eSpeak NG, with transcript,
  word/viseme alignment and synchronized lip/eye/face/body performance (`dialogue`).

## Quick start

```bash
# 1) Run the standalone packaged Linux client (no editor needed)
cd MorphRig/build/Linux
/home/morpheus/UnrealEngine/bin/ue-exec ./MorphRig.sh -windowed -ResX=1920 -ResY=1080

# 2) Inspect the editable source
blender MorphRig/source/Operative.blend

# 3) Watch the presentation videos
#    presentation/turntable.mp4
#    presentation/motion_showcase.mp4
#    presentation/face_performance.mp4
```

Inside the packaged client, controls are printed in the right HUD panel and in the face panel at the
bottom-left. Press **End** (or launch with `-AutoSequence`) to run the deterministic showcase
sequence; **R** resets the character; **Tab** opens the searchable animation browser containing all
96 entries.

### Controls

| Area | Keys |
|---|---|
| Locomotion | `WASD` move relative to facing, `Shift` run, `Ctrl` sprint (forward), `Q`/`E` rotate facing |
| Traversal | `Space` jump, `Alt+W/A/S/D` dash forward/back/left/right (2 m root motion), `F5` blink |
| Aim | `V` toggle aim layer, arrow keys adjust aim yaw (±60°) / pitch (±35°) |
| Cameras | `1` close 3/4 inspection, `2` full-body front, `3` full-body side, `4` top-down gameplay, `5` face close-up |
| Attacks / abilities | `F` ranged fire, `G` ranged burst, `H`/`J`/`K` melee 1/2/3, `X` reload, `Z` cast directional, `B` cast ground, `N` cast self, `M` deploy beacon |
| Channel / charge / uplink | `C` channel start/end, `Backspace` interrupt channel or cancel uplink, `6` charge start, `7` release, `8` cancel, `U` uplink start/end |
| Reactions / states | `0` cycle additive hit f/b/l/r, `Comma` stun toggle, `F6` sleep start/end, `F7` knockup → knockdown, `Period` knockdown/getup front, `Slash` knockdown/getup back, `Semicolon` death front, `Quote` death back, `Backslash` respawn |
| Presentation | `T` team accent (Cyan/Amber + icon), `L` cycle LOD 0/1/2, `O` team icon marker, `I` 1/10 instances, `P` pause, `[` / `]` play rate 0.5×–1.5×, `R` reset |
| Browser / sequence | `Tab` searchable animation browser (type letters/digits, Backspace, Up/Down, Enter play, Esc/Tab close), `End` deterministic showcase sequence |
| Face panel | `Home` cycle face preset / ClipCurves, `-` hold blink_L, `=` hold blink_R, `PgUp`/`PgDn` select viseme, `Insert` hold selected viseme, `Delete` clear manual face, `9` play dialogue speech |
| Gameplay | `9` dialogue (from anywhere except dead); `Esc` closes browser |

### Command-line automation

| Flag | Effect |
|---|---|
| `-AutoSequence` | Runs the 23-step deterministic sequence (~40 s game time), logs `SHOWCASE_TRACE` / markers and writes `Saved/ShowcaseSequenceTrace.txt`, then quits |
| `-AutoShot=<path>` | Takes an in-engine screenshot after 2.5 s gameplay and quits |
| `-AutoPerf` | 4 s warm-up + 8 s frame-time measurement; logs `MORPHRIG_PERF ...` and writes `Saved/perf_report.txt`, then quits |
| `-PerfInstances=N` | With `-AutoPerf`, spawns N simultaneous Operatives (1 or 10) |
| `-StartClip=<id>` `-StartCam=0..4` `-StartAmber` `-StartAim=<aim_id>` `-StartPause` | Optional start-state overrides for presentation captures |

## Deliverable map

```text
MorphRig/
  README.md                              this file
  source/
    Operative.blend                      editable character, 84-bone rig + controls, 96 actions + 96 FACE actions + 24 presets, 41 shape keys, 3 LODs, props, packed textures
    textures/                            40 procedurally generated PNG textures (max 1024)
    audio/dialogue.wav                   15.245 s original synthesized speech
    audio/dialogue.txt                   transcript
    audio/dialogue_alignment.json        words, phrases, viseme events, timing cues
    generators/                          build_character.py, char_rig_def.py, char_mesh_common.py, gen_textures.py,
                                         gen_dialogue.py, anim_lib.py, build_animations.py, rig_controls.py
  export/
    Operative.fbx                        LOD0 skinned mesh + 67-bone skeleton + 39 morphs (props joined by skinning)
    Operative_LOD1.fbx, Operative_LOD2.fbx
    PowerCell.fbx, Beacon.fbx            separate static props
    animations/<id>.fbx                  96 named baked animation takes (30 FPS)
    textures/                            40 PNGs
  unreal/
    MorphRig.uproject
    Config/                              DefaultEngine.ini, DefaultGame.ini, DefaultInput.ini
    Source/MorphRig/                     native C++ module (anim instance/proxy, showcase, controller, HUD, game mode, generated OperativeData.h)
    Content/Operative/                   imported Textures, Materials, Meshes, Animations, Audio, ShowcaseMap
  build/Linux/                           standalone packaged Linux showcase client (MorphRig.sh + pak/ucas/utoc)
  docs/
    rig_usage.md                         animator controls, IK/FK pose matching, rebake/export workflow
    animation_state_contract.md          blending/layers/state priorities/transitions/markers/aim/speeds/sequence
    skeleton_and_sockets.json            bones, hierarchy, axes, units, sockets, Unreal skeleton/morph facts
    animation_manifest.json              96-entry mapping: source action, FBX, Unreal asset, frames, FPS, duration, loop,
                                         root policy, layer, markers, entry/exit states, nominal speeds
    material_and_lod_report.json         LOD counts, material slots, textures, memory estimate, limits, UE import info
    face_animation_curves.json           96 clips of FACE curves (morph tracks + keys) for Unreal
    facial_presets.json                  expression preset values + viseme mapping
    ue_import_report.json                result of the Unreal import run
    performance_report.md                measured frame times, hardware/settings, 1 and 10 instances
    perf_samples/                        raw perf_report.txt samples + GPU polling CSV
    showcase_sequence_trace.txt          captured deterministic sequence trace (152 lines, 41 s)
    screenshots/                         in-engine -AutoShot captures of the packaged UE client (close 3/4 cyan/amber,
                                         full-body front amber, face close-up dialogue)
    THIRD_PARTY_ASSETS.csv               third-party tool/asset manifest + licenses
    build_and_import_instructions.md     full reproducible build, import, package, render pipeline
    known_issues.md                      honest list of limitations
  tools/
    export_and_bake.py                   Blender FBX/texture/report export
    export_face_curves.py                FACE action → JSON curves
    render_presentation.py               Cycles video renderer/encoder for the three MP4s
    gen_ue_data_header.py                generates OperativeData.h from manifests/curves
    ue_import_assets.py                  headless Unreal Python import pipeline
    build_linux.sh                       reproducible compile + cook + stage + pak script
  presentation/
    turntable.mp4                        1280x720, 30 FPS, 5 s neutral full-body turntable (Cycles render of source)
    motion_showcase.mp4                  960x540, 30 FPS, 26.7 s captioned motion/state overview (29 actions)
    face_performance.mp4                 1280x720, 30 FPS, 15.24 s close-up dialogue with synced audio
```

## Unreal showcase

`unreal/Source/MorphRig/` implements the real-time character without Blueprint graphs so that all
logic is reviewable as source:

* `OperativeAnimInstance.*` — `UOperativeAnimInstance` + `FOperativeAnimInstanceProxy`: evaluates the
  base sequence, an upper-body aim layer, directional additive hit layers and upper-body action
  overlays with crossfades, independent play rate and root neutralisation (root motion is applied by
  the actor). Clip/marker/preset tables and 96 FACE curve tracks come from `OperativeData.h`,
  generated from `docs/animation_manifest.json`, `docs/facial_presets.json`, `source/audio/dialogue_alignment.json`
  and `docs/face_animation_curves.json`.
* `OperativeShowcase.*` — `AOperativeShowcase` is the spawned Operative and demo room: floor, 20°
  ramp, five 20 cm steps, three moving aim targets, prop-contact station (table with power cell and
  beacon), camera modes, ground adaptation, state machine, face morph evaluation, event markers,
  tracers, flashes, deployed beacon spawn, deterministic sequence, performance mode, team accent,
  LOD switching, 10-instance spawner and HUD queries.
* `MorphRigPlayerController.*`, `MorphRigHUD.*`, `MorphRigGameMode.*` — keyboard input, searchable
  animation browser, multi-panel HUD (state/clip/time/rate/FPS/camera/markers/event log/sequence
  trace/controls/face panel/browser) and game mode spawn.

The three team-accent/identity cues are: cyan vs amber emissive/material variant (`M_Accent_Cyan` /
`M_Accent_Amber`), HUD team icon (diamond outline vs upward chevron), and an optional floating world
team icon above the head (`O`) — colour alone is not the only distinction.

## Character, rig and motion summary

* **Mesh**: procedural lofted/box/cylinder/ellipsoid parts with intentional edge loops around
  shoulders, elbows, wrists, fingers, hips, knees, ankles, eyelids and mouth; separate rigid armor
  pieces; UVs via smart projection with custom face-atlas UVs for mouth/teeth/tongue; LOD1/LOD2 are
  decimated derivations (52% / 27%) that keep the same material slots, props, UVs, shape keys,
  skeleton and 8-material setup.
* **Rig**: 67 deform bones including `root` → `pelvis` → 3 spine → neck → head → jaw/eyes/hair chain,
  clavicles/arms/twists/5-finger hands, legs/feet/toes, prop sockets `prop_cell`, `prop_beacon`,
  `emitter.L`, `blade.L`. 17 non-deforming animator controls and constraints (IK arms/legs with
  pole targets, foot roll/heel/ball pivots, look-at target, hand controls) driven by custom
  properties. See `docs/rig_usage.md`.
* **Facial**: 40 non-basis shape keys (L/R blink, squint, brow raise/lower, cheek raise, smile/frown
  L/R, wide, pucker, funnel, close, lip raises, tongue raise/out, jaw open, 17 visemes) + jaw and eye
  bones. In Unreal: 39 morph targets + eye/jaw bone animation from the imported actions + face
  curves from `FACE_*` actions. Expression presets: neutral, joy/confidence, anger, concern/sadness,
  surprise, pain, focus.
* **Dialogue**: "Operative Vex Seven online. I am holding this lane. Grid traffic is unstable, but I
  have the relay locked. Rerouting power, now. Network stabilized. Nothing gets through me."
  (15.245 s, source/audio/dialogue.wav; transcript and alignment alongside).
* **Animations**: all 96 required IDs, 30 FPS, baked on the deform skeleton; loops wrap cleanly;
  `dead_front/back` hold the exact final frames of `death_front/back`; aim grid samples follow yaw
  −60/0/+60° and pitch −35/0/+35°; `dash_*` carry 2 m root translation; melee/ranged/cast/reload/
  deploy/channel/charge/uplink/foot-contact markers are in `docs/animation_manifest.json`.

## Verification and reports

* Packaged Linux client verified outside the editor: loads `ShowcaseMap`, spawns the Operative,
  renders real materials/lighting, runs all states and the deterministic sequence, and captures
  screenshots via the in-engine screenshot path.
* `docs/performance_report.md` records the actual measured frame times at 1920×1080 for 1 and 10
  instances, resolution/windowed settings, CPU/RAM/GPU and the 4 s warm-up + 8 s sample protocol,
  together with the host's measured contention during capture.
* `docs/known_issues.md` lists remaining honest limitations (procedural stylized art quality,
  LOD1/LOD2 shape-key simplification, Blender-only corrective smooth modifier, interactive states
  not exposed for every sentence of the SPEC's gameplay-flavour clarifications, performance target
  behaviour under shared-host load, etc.).
* All third-party tools/fonts/licenses are listed in `docs/THIRD_PARTY_ASSETS.csv`; no third-party
  character, texture, motion or voice assets are used.
