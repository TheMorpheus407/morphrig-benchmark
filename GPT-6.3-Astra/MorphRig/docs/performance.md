# Packaged Linux performance

The test used the delivered Linux Development client in the neutral room on the supplied NixOS 26.05 host. Hardware was a Ryzen 9 9950X (16 cores, 32 threads), 91 GiB of RAM reported by Linux and a GeForce RTX 5090 (32,607 MiB, NVIDIA 595.71.05 driver).

All runs used Unreal 5.8.3, Vulkan SM6, a verified 1920 × 1080 viewport, 100% render scale, FXAA, scalability group level 3 and the project overrides in DefaultEngine.ini. Motion blur, dynamic GI, ray tracing and VSync were disabled. No frame generation or fixed timestep was used. The HUD, dynamic shadows, automatic LOD selection and full room stayed on.

## Results

| Presentation | Units | Frames | Mean ms | P50 ms | P95 ms | P99 ms | FPS |
|---|---:|---:|---:|---:|---:|---:|---:|
| windowed | 1 | 84 | 120.08 | 87.00 | 318.53 | 408.96 | 8.33 |
| windowed | 10 | 91 | 109.79 | 75.58 | 303.01 | 854.13 | 9.11 |
| tuned | 1 | 115 | 87.29 | 69.92 | 180.58 | 236.24 | 11.46 |
| tuned | 10 | 109 | 91.37 | 77.79 | 166.22 | 242.54 | 10.94 |
| offscreen | 1 | 704 | 14.21 | 10.88 | 32.99 | 67.24 | 70.35 |
| offscreen | 10 | 557 | 17.99 | 12.19 | 47.06 | 109.99 | 55.58 |

**Neither windowed run met 60 FPS.** The extra scheduling options improved the measured throughput and reduced long stalls on this host. For interactive inspection under heavy load try `tools/build_linux.sh run -onethread -corelimit=4`. Offscreen throughput averaged above 60 FPS with one unit and fell below it with ten. Even the one-unit offscreen sample shows long frames beyond the 16.67 ms target.

## Method

The player selected the wide camera and ran relaxed idle. After six seconds of warmup, it recorded ten seconds of frames. It then enabled the nine additional units with staggered animation phases and repeated both warmup and measurement. Each character has its own pose evaluation. Timing used elapsed wall time between game ticks from FPlatformTime::Seconds(). The table reports throughput as 1000 divided by mean frame time in milliseconds. Percentiles use the zero-based sorted sample at floor(fraction × count). All spikes are included.

The windowed run used normal engine scheduling and SDL X11 presentation. The tuned run used the same display with the `-onethread -corelimit=4` scheduling options. Offscreen used the same options and rendered to an offscreen surface. It measures engine throughput without window presentation. These were consecutive samples on a shared machine. High load averages and audio buffer underruns in the windowed run indicate contention. The results cannot isolate its cause or predict frame times on an idle host.

## Repeat from MorphRig

```bash
tools/build_linux.sh run -stdout -FullStdOutLogOutput -unattended -NoVSync -ForceRes -MorphBench
tools/build_linux.sh run -stdout -FullStdOutLogOutput -unattended -NoVSync -ForceRes -MorphBench -onethread -corelimit=4
tools/build_linux.sh run -stdout -FullStdOutLogOutput -unattended -NoVSync -ForceRes -MorphBench -onethread -corelimit=4 -RenderOffscreen
```

Each run replaces `build/Linux/MorphRig/Saved/frame_times.csv`. The archived samples under `docs/validation` pair `frame_times_*.csv` with `host_*.log` for each presentation. Each log includes UTC start and end times, Linux load averages, host memory, a pre-launch GPU snapshot and excerpts from that invocation's Unreal log. The JPGs were captured separately while exercising the interactive controls and do not measure benchmark performance.

In both runs with the optional single-thread settings, the Unreal RHI logged a handled check of its pipeline precompilation counter on startup. Both completed the benchmark. The default windowed pass did not log this check.
