# Standalone verification

The Linux x86-64 archive launched without the Unreal Editor on Unreal Engine 5.8.3. It resolved all 96 motion and pose entries and registered 40 separate face controls. The imported character has nine attachment sockets and three LODs. The cooked mesh measures exactly 180 cm at bind, with 78 bones and eight character materials. The runtime dump confirms matched bind and animation root yaw at 0° and a swept forward dash of 200.00 cm.

The real-time demonstration exercised diagonal travel with an aimed three-shot burst and additive hit, channel interruption, charge at 0.5×, reload at 1.5×, a dash, beacon deployment, front knockdown and recovery, death during a jump, respawn and the 13.7 s speech performance. The offscreen run used the SDL dummy audio device and triggered the imported dialogue at sample 0. [Event trace](verification/demonstration_trace.csv), [runtime log](verification/runtime_summary.log)

The screenshots are from the same packaged run. [Top-down burst](verification/top_down.png), [reload](verification/reload.png), [dialogue](verification/dialogue.png)

## RTX 5090 benchmark

The standalone Vulkan SM6 client rendered the neutral range at 1920×1080 and 100% resolution scale. The test used TAA, LOD0, no VSync, no dynamic resolution and no frame generation. Each count warmed for three seconds before approximately five seconds of platform-clock frame-time measurements.

| Animated Operatives | Frames | Mean frame time | p95 frame time | Mean FPS |
| --- | ---: | ---: | ---: | ---: |
| 1 | 3,769 | 1.327 ms | 1.783 ms | 753.63 |
| 10 | 3,406 | 1.468 ms | 1.952 ms | 681.02 |

Host hardware was a Ryzen 9 9950X with 16 cores, 32 threads and 91.88 GiB of RAM, plus an RTX 5090 with 32,607 MiB of VRAM and NVIDIA driver 595.71.05. The supplied X11 virtual display returned a Vulkan presentation error with the NVIDIA ICD. The benchmark used offscreen GPU rendering. The Mesa Vulkan fallback crashed during graphics pipeline creation. Windowed controls could not be exercised on this virtual display. [Benchmark settings](verification/benchmark.json), [one-instance samples](verification/frame_times_1.csv), [ten-instance samples](verification/frame_times_10.csv)
