# MorphRig — Known Issues, Limitations & Engineering Notes

This document records genuine technical caveats, deliberate scope boundaries, and verified behaviors observed during Blender and Unreal Engine 5.8.3 testing.

## 1. Real-Time Lighting & Material Scope
- **Stylized-Realistic Procedural PBR:** All 23 textures (`source/textures/`, `export/textures/`, 1K–2K) are procedurally authored from scratch via `source/generators/generate_textures.py` with no external photogrammetry scans or store textures. Facial skin uses standard Unreal PBR (`MI_Operative_Skin`) rather than a heavy multi-pass Subsurface Scattering profile so 10 simultaneous animated Operatives stay well above 60 FPS at 1920×1080 Vulkan SM6.
- **Unreal DirectX Normal Convention:** Blender generates OpenGL (`+Y` up) tangent-space normal maps; `tools/import_to_unreal.py` sets `flip_green_channel = True` on all `*_Normal` assets so UE5 DirectX (`-Y`) shading aligns cleanly with Blender renders.

## 2. Secondary Motion & Cloth/Hair Simulation
- **Authored Damped Springs + Clamped Runtime Follow-Through:** The dorsal neural cable (`sec_cable_01..04`) and asymmetrical hair fringe (`sec_hair_01..03`) carry authored damped-spring motion baked into the 96 FBX clips plus a runtime velocity-clamped spring damper (`±18 deg` cap) in `UOperativeAnimInstance`. Full Chaos Cloth / Groom Hair simulation is intentionally omitted to guarantee zero runaway explosions during 200 cm dashes, knockups, knockdowns, or 10-operative stress scenes.

## 3. Ground Foot IK & Action-Rate Scaling (`0.5x – 1.5x`)
- **Damped IK Filtering:** Ground Foot IK (`UpdateGroundFootIK` + analytical two-bone leg solver in `FOperativeAnimProxy::ApplyGroundFootIK`) filters pelvis and foot Z offsets smoothly (`FInterpTo`) to prevent jitter on the 20° ramp and 20 cm steps. Rapid lateral jumps onto sharp step corners can exhibit a ~80–120 ms settling ramp before full foot lock.
- **Playback Rate Bounds:** Action-rate scaling is clamped to `0.5x – 1.5x` and verified for marker deduplication (no duplicated melee hits, muzzle fires, or reload handoffs). Unbounded playback speeds outside this contract are intentionally disallowed.

## 4. Speech Synthesis & Lip-Sync Alignment
- **Synthesized Speech:** `source/audio/dialogue.wav` (16.411 s, 44.1 kHz 16-bit mono) was generated via `piper-tts` (`en_US-ljspeech-medium`, MIT / Public Domain LJ Speech) and aligned to 154 phonemes using `espeak-ng --ipa=1` combined with acoustic RMS speech-activity detection (`source/generators/generate_dialogue_audio.py`). Because alignment uses forced phonetic distribution within detected acoustic syllable envelopes rather than a neural MFA aligner, subtle coarticulation timing can vary by ±1–2 frames (~33–66 ms) on rapid consonant clusters.

## 5. Standalone Linux Client Execution & Environment
- **NixOS FHS Wrapper:** On NixOS hosts (see `environment.json`), both Unreal Engine commandlets and the packaged Linux showcase client (`build/Linux/MorphRig.sh`) must be launched through `ue-exec` so Unreal's standard Linux shared-library runtime paths resolve cleanly.
- **Headless Offscreen vs. Interactive Audio:** Automated CI/benchmark verification runs with `-RenderOffScreen -nosound -unattended` (full Vulkan SM6 GPU rendering without opening a desktop window). Launching interactively without `-nosound` enables live `SW_Dialogue` WAV playback synchronized with the `dialogue` state.
- **Unreal Build Tool HotReload Flag:** When rebuilding C++ modules inside the NixOS FHS container via `Build.sh`, `-NoHotReload -NoLiveCoding` is required (already configured inside `tools/build_linux.sh`) to avoid a UE 5.8.3 UBT empty-path exception in `HotReload.ShouldDoHotReloadFromIDE`.
