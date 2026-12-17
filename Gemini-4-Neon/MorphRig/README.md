# MorphRig — Cyberpunk Operative ("Kestrel")

Original real-time cyberpunk Operative character asset, control rig, facial rig with synchronized spoken speech, complete 96-entry animation inventory, Unreal Engine 5.8.3 integration, standalone packaged Linux x86-64 showcase client, and presentation renders authored cleanly for **MORPHRIG v1.2**.

---

## 1. Character Design & Verified Technical Budget

**Identity:** *Kestrel* — compact, high-readability cyberpunk tactical Operative (`1.80 m` / `180 cm` standing height) designed for third-person close inspection and top-down ~52° gameplay (~120 px projected height). Silhouette contrasts an organic left arm/hand and sleek cropped tactical armor vest against a visibly cybernetic right forearm housing an integrated wrist emitter, removable power cell, retractable forearm blade (`+26.5 cm` travel), dorsal neural cable (`sec_cable_01..04`), asymmetric swept hair fringe (`sec_hair_01..03`), and hip-docked deployable recon beacon (`SM_Operative_Beacon`).

| Metric | Measured Deliverable | Spec Budget / Requirement | Status |
|---|---|---|---|
| **Standing Height (Scale 1.0)** | `1.7979 m` (Blender) / `179.79 cm` (UE5 `SK_Operative`) | `1.80 m` / `180 cm` at scale `1.0` | Pass |
| **LOD0 Triangles (`Operative_LOD0`)** | `27,798` tris (`14,431` verts) | `<= 80,000` tris | Pass |
| **LOD1 Triangles (`Operative_LOD1`)** | `16,634` tris (`8,771` verts) — distinct mesh | `<= 40,000` tris | Pass |
| **LOD2 Triangles (`Operative_LOD2`)** | `9,416` tris (`5,069` verts) — distinct mesh | `<= 20,000` tris | Pass |
| **Material Slots** | `7` slots (`Skin, Eyes, Hair, Mouth, Suit, ArmorCyber, TeamAccent`) | `<= 8` slots | Pass |
| **Textures** | `23` procedural PBR maps (`1024×1024` & `2048×2048`, `~69.3 MB` est. BC7) | `<= 4096×4096` | Pass |
| **Deformation Skeleton (`DEF`)** | `75` connected bones under single `root` (`pelvis` separated) | Clean single-root hierarchy | Pass |
| **Control Rig (`Operative.blend`)** | `179` total bones (IK/FK arms & legs, reverse foot, 30 finger bones, props, face, secondary) | Editable rig + `0.002 mm` rest accuracy | Pass |
| **Max Bone Influences / Vertex** | `4` (all 3 LODs) | `<= 8` | Pass |
| **Morph Targets / Shape Keys** | `57` (`49` independent L/R face + `11` active visemes + `8` body correctives) | Independent L/R face + documented visemes | Pass |
| **Named Animations & Poses** | `96 / 96` (`84` motions + `12` static poses) @ `30 FPS` | Exact 1-to-1 match with `required_animations.csv` | Pass |
| **Root Motion Policy** | `dash_f/b/l/r` (`2.00 m` / `200 cm` root motion); `92` clips `in_place` (`< 0.5 mm` drift) | Strict root-motion & in-place split | Pass |
| **Synchronized Speech (`dialogue`)** | `16.411 s` (`492` frames @ `30 FPS`, `37` words, `154` aligned phonemes, `12` viseme classes) | `12–18 s` audible speech + aligned lip-sync | Pass |
| **Team Variants** | **Team A:** Vanguard Cyan (`#00E0FF`) + Double-Chevron/Diamond<br>**Team B:** Solar Amber (`#FF6C16`) + Split-Hex/Triple-Bar | Distinguishable beyond color alone | Pass |

**Spoken Line (`source/audio/dialogue.txt`):**
> *"Relay three is drifting off-phase. Hold the center lane. Wait, feedback spike on the north trunk! Rerouting power through the backup conduit now. There! Signal locked, network stabilized. This sector is ours. Push forward on my mark."*

---

## 2. Deliverable Directory Map

Every deliverable required by Section 11 resides cleanly under `MorphRig/` using relative paths:

| Deliverable | Relative Path | Contents |
|---|---|---|
| **Overview & Controls** | `README.md` | This document |
| **Editable Blender Source** | `source/Operative.blend` | LOD0/1/2, 179-bone Control Rig + 75-bone DEF skeleton, embedded `operative_rig_ui.py` N-Panel, 192 Slotted Actions (`96` editable `CTRL_*` + `96` baked `<id>`) |
| **Source PBR Textures** | `source/textures/*.png` | 23 procedural PBR maps (BaseColor, Normal, ORM, Emissive, Team A/B) |
| **Spoken Dialogue Audio & Alignment** | `source/audio/dialogue.wav`<br>`source/audio/dialogue.txt`<br>`source/audio/dialogue_alignment.json` | 44.1 kHz 16-bit mono WAV (`16.411 s`), transcript, and 154-phoneme / 12-viseme alignment table |
| **Procedural Source Generators** | `source/generators/*.py` | Complete reproducible Python scripts (`generate_dialogue_audio.py`, `generate_textures.py`, `rig_schema.py`, `build_meshes.py`, `build_rig_and_face.py`, `operative_rig_ui.py`, `build_base_blend.py`, `animation_specs.py`, `anim_rig_helpers.py`, `build_animations.py`) |
| **Exported Meshes & Prop** | `export/Operative.fbx`<br>`export/Operative_LOD1.fbx`<br>`export/Operative_LOD2.fbx`<br>`export/SM_Operative_Beacon.fbx` | Exported LOD0/1/2 skeletal meshes (with 57 morph targets & 7 material slots) and standalone deployable recon beacon |
| **Exported Baked Animations** | `export/animations/<id>.fbx` | All 96 named baked FBX clips at 30 FPS (skeleton + morph curves + pose markers) |
| **Exported Textures** | `export/textures/*.png` | Export copy of all 23 PBR maps |
| **Unreal Engine 5.8.3 Project** | `unreal/MorphRig.uproject`<br>`unreal/Source/MorphRig/*`<br>`unreal/Content/Operative/*`<br>`unreal/Config/*` | Native C++ `UOperativeAnimInstance` (`FAnimInstanceProxy`), `AOperativeCharacter`, `AShowcaseGameMode`, `AShowcaseHUD`, imported `SK_Operative` (3 LODs, 57 morphs, 11 sockets), 9 materials, 23 textures, `SW_Dialogue`, `SM_Operative_Beacon`, all 96 `AnimSequence`s, `L_MorphRigShowcase` map |
| **Packaged Standalone Linux Build** | `build/Linux/MorphRig.sh` | Cooked, paked, standalone Linux x86-64 showcase client running outside Unreal Editor |
| **Documentation & Reports** | `docs/rig_usage.md`<br>`docs/skeleton_and_sockets.json`<br>`docs/animation_manifest.json`<br>`docs/animation_state_contract.md`<br>`docs/material_and_lod_report.json`<br>`docs/THIRD_PARTY_ASSETS.csv`<br>`docs/build_and_import_instructions.md`<br>`docs/known_issues.md`<br>`docs/benchmark_frametimes.json`<br>`docs/showcase_trace.log` | Rig & viseme guide, full 75-bone & 11-socket manifest, complete 96-clip manifest, state/transition contract, LOD & texture memory report, asset provenance CSV, build instructions, honest limitations, verified benchmark JSON, and deterministic trace log |
| **Build & Pipeline Tools** | `tools/export_and_bake.py`<br>`tools/import_to_unreal.py`<br>`tools/build_linux.sh` | Reproducible Blender rebake/export, headless UE5 asset importer, and one-command Linux package builder |
| **Presentation Videos** | `presentation/turntable.mp4`<br>`presentation/motion_showcase.mp4`<br>`presentation/face_performance.mp4` | `1280×720 @ 30 FPS` H.264 renders directly from the delivered real-time `Operative_LOD0` asset (`turntable.mp4` 11.0 s, `motion_showcase.mp4` 22.3 s, `face_performance.mp4` 20.4 s with synced AAC speech audio) |

---

## 3. Running the Standalone Linux Showcase

On the NixOS reference host (`environment.json`), launch via the `ue-exec` runtime wrapper:

```bash
export UE_EXEC="${UE_EXEC:-$HOME/UnrealEngine/bin/ue-exec}"

# Interactive 1920x1080 showcase window (keyboard, mouse & clickable HUD + live WAV speech audio)
"$UE_EXEC" ./MorphRig/build/Linux/MorphRig.sh -ResX=1920 -ResY=1080 -windowed

# Deterministic automated showcase + 1-vs-10 benchmark (offscreen Vulkan, writes Saved/Logs/)
"$UE_EXEC" ./MorphRig/build/Linux/MorphRig.sh \
  -RenderOffScreen -ResX=1920 -ResY=1080 -AutoShowcase -ExitAfterShowcase -nosound -unattended
```

---

## 4. Interactive Showcase Controls & HUD

The showcase room provides neutral 3-point + floor-bounce studio lighting, a 2 m calibration floor grid, a **20° calibration ramp** (`+Y`), **5 × 20 cm steps** (`-Y`), a **prop-contact floor pad** (`+X`), and a **movable cyan aim orb** (`Arrow` keys). All states, clips, facial expressions, and toggles are accessible both via hotkeys and via the clickable right-hand **HUD panel** (no source changes needed).

### Keyboard & Mouse Shortcuts
| Input | Action |
|---|---|
| `W / A / S / D` | 8-direction movement with independent facing (`Walk` / `Run` / `Sprint`) |
| `Hold Shift` / `Hold Alt` | Forward `Sprint` (`650 cm/s`) / `Walk` (`150 cm/s`); default is `Run` (`400 cm/s`) |
| `Space` | Jump (`jump_start -> jump_air -> fall -> land_light/heavy`) |
| `Right Mouse Drag` / `Wheel` | Orbit & zoom inspection camera |
| `1 / 2 / 3 / 4` | Cameras: `1` Close 3rd-Person, `2` Full-Body Front/Side, `3` Top-Down 52° (~120 px), `4` Facial Close-Up |
| `Arrow Keys` | Move the floating Aim Target Orb left/right/up/down |
| `J` | 3-hit Melee Combo (`melee_1 -> melee_2 -> melee_3`) with retractable blade markers |
| `K` / `L` | Moving Upper-Body `ranged_fire` / 3-shot `ranged_burst` |
| `R` | Physical `reload` (removable power cell handoff layered over movement) |
| `C` | Directional Cast (`cast_directional`); HUD also exposes `cast_ground` and `cast_self` |
| `G` | `deploy` kneeling recon beacon placement (spawns world `SM_Operative_Beacon` on `deploy_place_release`) |
| `E` | Root-Motion `dash` (`dash_f/b/l/r` based on movement input, `200 cm` capsule sweep) |
| `Q` | Event-driven `blink_out -> blink_in` (`400 cm` teleport strictly on `blink_teleport` marker) |
| `V` / `B` / `U` | Toggle `Channel` / `Charge` (start -> loop/hold -> end/release) / `Uplink` |
| `X` | Midway forced Interrupt / Cancel (`channel_interrupt`, `charge_cancel`, `uplink_cancel`) |
| `F1 / F2 / F3 / F4` | Additive directional hits (`hit_f`, `hit_b`, `hit_l`, `hit_r`) while idle or moving |
| `F5` | Play synchronized 16.41 s `dialogue` facial + speech WAV performance |
| `F6` | Toggle **1 Operative** vs **10 Simultaneous Animated Operatives** |
| `F7` | Toggle live 75-bone **Skeleton & Socket Debug Overlay** |
| `F9` | Start/restart the **Deterministic Automated Showcase Sequence** (prints trace to `Saved/Logs/`) |
| `Backspace` | Reset character to neutral spawn, clean `idle_combat`, clear disables/props |

### Clickable Right-Hand HUD Panel (3 Tabs + Collapse)
1. **Actions/States Tab:** Camera switcher (`1–4`), Team A Cyan / Team B Amber switcher, Non-color Geometric Icon/Ring toggle, LOD switcher (`Auto / LOD0 / LOD1 / LOD2`), Material view (`Textured / Neutral Clay`), Skeleton overlay toggle, `1x / 10x` Operatives toggle, Action-Rate slider (`0.50x – 1.50x` + quick presets), Manual vs Aim-Orb Aim Yaw/Pitch sliders, Combat/Abilities/Interrupts, Mobility, Hits, Disables (`Stun, Sleep, Knockback, Knockup, KD Front/Back, Auto Getup`), Status modifiers (`Root, Silence, Disarm, Stasis, Wounded`), Death Front/Back & Respawn, Socials, `PLAY SPEECH`, `Run Auto Showcase (F9)`, and `RESET ALL`.
2. **96 Clips Tab:** Live searchable animation browser with click-to-type filter box, paging controls, loop toggle, and instant playback of every one of the 96 required IDs.
3. **Facial Rig Tab:** One-click expression presets (`Neutral, Joy/Conf, Anger, Concern, Surprise, Pain, Focus`), live Eye Gaze Yaw/Pitch sliders, and individual L/R morph sliders (blinks, brows, smile, jaw, and visemes).

---

## 5. Measured Real-Time Performance Benchmark (1920×1080)

Measured directly on the packaged standalone Linux executable (`MorphRig/build/Linux/MorphRig.sh`) outside Unreal Editor after a dedicated 2.0 s Vulkan shader/PSO warmup step, with **zero generated frames** (full log in `docs/benchmark_frametimes.json` and trace in `docs/showcase_trace.log`):

- **Reference Host (`environment.json`):** NixOS 26.05 x86-64 (kernel 6.18.43), AMD Ryzen 9 9950X (16C/32T), 91 GiB RAM, NVIDIA GeForce RTX 5090 (32 GiB, driver 595.71.05).
- **Engine & Render Settings:** Unreal Engine 5.8.3 Linux Development, Vulkan SM6 (`SF_VULKAN_SM6`), `1920×1080`, Lumen GI (`r.DynamicGlobalIlluminationMethod=1`), Virtual Shadow Maps (`r.Shadow.Virtual.Enable=1`), TSR anti-aliasing (`r.AntiAliasingMethod=4`), Auto-Exposure disabled, Motion Blur disabled, Frame Rate Smoothing disabled, Generated Frames disabled.

| Scenario | Warmed-Up Samples | Avg Frame Time | Avg FPS | P95 Frame Time | P99 Frame Time | Min Frame Time | Target (`>= 60 FPS`) |
|---|---|---|---|---|---|---|---|
| **1 Operative** | `361` frames | `6.658 ms` | **`150.19 FPS`** | `10.281 ms` | `12.608 ms` | `2.692 ms` | **Pass (`2.50×` target)** |
| **10 Simultaneous Animated Operatives** | `350` frames | `8.341 ms` | **`119.89 FPS`** | `11.754 ms` | `14.685 ms` | `3.348 ms` | **Pass (`2.00×` target, `> 60 FPS` at P99)** |

---

## 6. Reproducible Build & Export Commands

See `docs/build_and_import_instructions.md` for detailed steps:

```bash
# Rebake edited CTRL_* actions in source/Operative.blend & re-export LOD0/1/2, Beacon, and 96 FBX clips
blender -b --factory-startup --python-exit-code 1 -P MorphRig/tools/export_and_bake.py -- --rebake

# Compile C++, cook, pak, and package standalone Linux client -> MorphRig/build/Linux/
./MorphRig/tools/build_linux.sh

# Full end-to-end rebuild from procedural generators -> .blend -> FBX -> UE5 import -> Linux package
./MorphRig/tools/build_linux.sh --full
```
